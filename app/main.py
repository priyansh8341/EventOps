from contextlib import asynccontextmanager
from pathlib import Path
import asyncio
import hashlib
import io
import json
import os
import re
import secrets
import time
import logging
from typing import Literal
from fastapi import FastAPI,Request,HTTPException,Header
from fastapi.responses import JSONResponse,Response,FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,ConfigDict,field_validator
from sqlalchemy import select,func,or_
from sqlalchemy.exc import IntegrityError
import qrcode
import qrcode.image.svg
from redis.exceptions import RedisError
from .login_limits import shared_login_allowed
from .metrics import install_metrics
from .db import Base,engine,Session,ROOT
from .models import User,LoginSession,Event,Membership,Booth,Visitor,Checkin,Job,Attempt,Receipt,Audit,Idempotency,Investigation,now,uid
from .security import user_for,membership,verify,session_hash
from .seed import seed
from .worker import process_one
from .copilot import blocked
from .answers import compose,REFUSAL
from .catalog import metadata
from .investigator import ai_status,investigate,scoped_run,present,approve

class Contract(BaseModel):model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class Login(Contract):
    email:str=Field(max_length=150)
    password:str=Field(min_length=1,max_length=200)
class Registration(Contract):
    name:str=Field(min_length=2,max_length=100)
    email:str=Field(min_length=5,max_length=150)
    @field_validator('email')
    @classmethod
    def email_valid(cls,value):
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',value):raise ValueError('Enter a valid email address')
        return value.casefold()
class Scan(Contract):
    token:str=Field(min_length=10,max_length=200)
    booth_id:str=Field(min_length=1,max_length=100)
class Delivery(Contract):
    visitor_id:str=Field(min_length=1,max_length=100)
    fail_until:int=Field(default=0,ge=0,le=99,strict=True)
class Retry(Contract):
    reason:str=Field(min_length=10,max_length=500)
    recover_simulator:bool=False
class Question(Contract):
    question:str=Field(min_length=5,max_length=600)
    confirmed_tool:Literal['overview','delivery_failures','booth_activity','incomplete_visits']|None=None

class IncidentQuestion(Contract):
    question:str=Field(default='Investigate the failed deliveries and propose a safe recovery.',min_length=5,max_length=600)
    job_ids:list[str]=Field(default_factory=list,max_length=5)
    @field_validator('job_ids')
    @classmethod
    def unique_ids(cls,items):
        if len(set(items))!=len(items) or any(not 1<=len(x)<=100 for x in items):raise ValueError('Choose up to five unique delivery IDs.')
        return items

class Approval(Contract):
    reason:str=Field(min_length=10,max_length=500)
    action:Literal['retry_simulated_deliveries']
    confirmed:Literal[True]

class DemoIncident(Contract):
    scenario:Literal['timeout']='timeout'

async def worker_loop():
    while True:
        try:await asyncio.to_thread(process_one)
        except Exception as exc:logging.getLogger('eventops.worker').warning('Worker transaction failed: %s',type(exc).__name__)
        await asyncio.sleep(2)

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with Session() as db:seed(db)
    task=asyncio.create_task(worker_loop()) if os.getenv('EVENTOPS_EMBEDDED_WORKER','1')=='1' else None
    yield
    if task:
        task.cancel()
        try:await task
        except asyncio.CancelledError:pass

app=FastAPI(title='EventOps API',version='0.3.0',lifespan=lifespan)
install_metrics(app)
login_limits={}

@app.middleware('http')
async def security_headers(request,call_next):
    origin=request.headers.get('origin')
    allowed={str(request.base_url).rstrip('/'),'http://127.0.0.1:5173','http://localhost:5173'}
    if request.method in {'POST','PUT','DELETE','PATCH'} and origin and origin not in allowed:
        return JSONResponse({'detail':'Cross-origin writes rejected'},status_code=403)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='no-referrer'
    response.headers['Cache-Control']='no-store'
    return response

def audit(db,event_id,user,action,detail):db.add(Audit(event_id=event_id,actor=user.name,action=action,detail=detail))
def mutation(db,user,event_id,key,action,payload,operation):
    if not key or len(key)<8 or len(key)>128:raise HTTPException(422,'Provide an Idempotency-Key of 8-128 characters.')
    scoped=user.id+':'+event_id+':'+key
    digest=hashlib.sha256(json.dumps([action,payload],sort_keys=True).encode()).hexdigest()
    existing=db.get(Idempotency,scoped)
    if existing:
        if existing.digest!=digest:raise HTTPException(409,'This idempotency key was already used with a different request.')
        return json.loads(existing.response)
    try:
        result=operation()
        db.add(Idempotency(key=scoped,digest=digest,response=json.dumps(result)))
        db.commit();return result
    except IntegrityError:
        db.rollback()
        existing=db.get(Idempotency,scoped)
        if existing and existing.digest==digest:return json.loads(existing.response)
        raise HTTPException(409,'A conflicting record already exists. Refresh and try again.')

def snapshot(db,event_id):
    visitors=list(db.scalars(select(Visitor).where(Visitor.event_id==event_id).order_by(Visitor.created.desc())))
    booths=list(db.scalars(select(Booth).where(Booth.event_id==event_id)))
    checks=list(db.scalars(select(Checkin).join(Visitor,Checkin.visitor_id==Visitor.id).where(Visitor.event_id==event_id)))
    seen={(c.visitor_id,c.booth_id) for c in checks};required={b.id for b in booths if b.required}
    visitor_rows=[dict(id=v.id,name=v.name,email=v.email,token=v.token,created=v.created,visited=sum((v.id,b.id) in seen for b in booths),required_visited=sum((v.id,b) in seen for b in required),checked_booth_ids=[b.id for b in booths if (v.id,b.id) in seen],eligible=bool(required) and all((v.id,b) in seen for b in required)) for v in visitors]
    names={v.id:v.name for v in visitors}
    jobs=list(db.scalars(select(Job).where(Job.event_id==event_id).order_by(Job.created.desc())))
    queue=[dict(id=j.id,visitor_id=j.visitor_id,name=names.get(j.visitor_id,'Visitor'),status=j.status,attempts=j.attempts,max_attempts=j.max_attempts,last_error=j.last_error,available=j.available,created=j.created) for j in jobs]
    booth_rows=[dict(id=b.id,name=b.name,required=b.required,**metadata(b),count=sum(c.booth_id==b.id for c in checks)) for b in booths]
    return dict(visitors=visitor_rows,booths=booth_rows,jobs=queue,stats=dict(registered=len(visitors),checkins=len(checks),eligible=sum(v['eligible'] for v in visitor_rows),delivered=sum(j.status=='delivered' for j in jobs),attention=sum(j.status=='dead' for j in jobs),queued=sum(j.status in {'pending','processing'} for j in jobs)),timeline=[dict(id=c.id,created=c.created) for c in checks])

@app.get('/api/health')
def health():return {'ok':True,'version':'0.3.0','delivery_provider':'local-simulator'}

@app.post('/api/login')
def login(payload:Login,request:Request):
    address=request.client.host if request.client else 'local'
    stamp = now()
    try:
        allowed = shared_login_allowed(address)
    except RedisError as exc:
        raise HTTPException(503, "Sign-in is temporarily unavailable.") from exc
    if allowed is None:
        attempts = [t for t in login_limits.get(address, []) if t > stamp - 60]
        allowed = len(attempts) < 12
        if allowed:
            login_limits[address] = [*attempts, stamp]
    if not allowed:
        raise HTTPException(429, "Too many sign-in attempts. Wait one minute.")
    with Session() as db:
        user=db.scalar(select(User).where(User.email==payload.email.casefold()))
        if not user or not verify(payload.password,user.password):raise HTTPException(401,'Email or password is incorrect.')
        token=secrets.token_urlsafe(32);db.add(LoginSession(token_hash=session_hash(token),user_id=user.id,expires=stamp+8*3600));db.commit()
        response=JSONResponse(dict(name=user.name,email=user.email))
        response.set_cookie('eventops_session',token,httponly=True,samesite='strict',max_age=8*3600,secure=os.getenv('EVENTOPS_COOKIE_SECURE','0')=='1')
        return response

@app.post('/api/logout')
def logout(request:Request):
    with Session() as db:
        auth=db.get(LoginSession,session_hash(request.cookies.get('eventops_session','')))
        if auth:db.delete(auth);db.commit()
    response=JSONResponse({'ok':True});response.delete_cookie('eventops_session');return response

@app.get('/api/me')
def me(request:Request):
    with Session() as db:
        user=user_for(db,request)
        events=db.execute(select(Event,Membership.role).join(Membership,Membership.event_id==Event.id).where(Membership.user_id==user.id).order_by(Event.name)).all()
        return dict(name=user.name,email=user.email,events=[dict(id=e.id,name=e.name,venue=e.venue,role=role) for e,role in events])

@app.get('/api/events/{event_id}/workspace')
def workspace(event_id:str,request:Request):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id)
        return snapshot(db,event_id)

@app.post('/api/events/{event_id}/visitors',status_code=201)
def register(event_id:str,payload:Registration,request:Request,idempotency_key:str|None=Header(None)):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id,write=True)
        def operation():
            visitor=Visitor(event_id=event_id,**payload.model_dump());db.add(visitor);db.flush()
            audit(db,event_id,user,'visitor.registered',visitor.name+' · '+visitor.id)
            return dict(id=visitor.id,name=visitor.name,token=visitor.token)
        return mutation(db,user,event_id,idempotency_key,'registration',payload.model_dump(),operation)

@app.get('/api/events/{event_id}/visitors/{visitor_id}/qr')
def qr(event_id:str,visitor_id:str,request:Request):
    with Session() as db:
        membership(db,user_for(db,request),event_id)
        visitor=db.get(Visitor,visitor_id)
        if not visitor or visitor.event_id!=event_id:raise HTTPException(404,'Visitor not found')
        image=qrcode.make(visitor.token,image_factory=qrcode.image.svg.SvgPathImage)
        buffer=io.BytesIO();image.save(buffer)
        return Response(buffer.getvalue(),media_type='image/svg+xml')

@app.post('/api/events/{event_id}/checkins')
def checkin(event_id:str,payload:Scan,request:Request,idempotency_key:str|None=Header(None)):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id,write=True)
        def operation():
            visitor=db.scalar(select(Visitor).where(Visitor.token==payload.token,Visitor.event_id==event_id))
            booth=db.get(Booth,payload.booth_id)
            if not visitor or not booth or booth.event_id!=event_id:raise HTTPException(404,'Visitor or booth not found in this event.')
            previous=db.scalar(select(Checkin).where(Checkin.visitor_id==visitor.id,Checkin.booth_id==booth.id))
            if previous:return dict(duplicate=True,name=visitor.name,booth=booth.name,id=previous.id)
            check = Checkin(visitor_id=visitor.id, booth_id=booth.id)
            try:
                with db.begin_nested():
                    db.add(check)
                    db.flush()
            except IntegrityError:
                previous = db.scalar(
                    select(Checkin).where(
                        Checkin.visitor_id == visitor.id, Checkin.booth_id == booth.id
                    )
                )
                if previous is None:
                    raise
                return dict(duplicate=True, name=visitor.name, booth=booth.name, id=previous.id)
            audit(db,event_id,user,'visitor.checked_in',visitor.name+' · '+booth.name)
            return dict(duplicate=False,name=visitor.name,booth=booth.name,id=check.id)
        return mutation(db,user,event_id,idempotency_key,'checkin',payload.model_dump(),operation)

@app.post('/api/events/{event_id}/deliveries',status_code=201)
def delivery(event_id:str,payload:Delivery,request:Request,idempotency_key:str|None=Header(None)):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id,write=True)
        def operation():
            visitor=db.get(Visitor,payload.visitor_id)
            if not visitor or visitor.event_id!=event_id:raise HTTPException(404,'Visitor not found')
            if db.scalar(select(Job.id).where(Job.visitor_id==visitor.id)):raise HTTPException(409,'This visitor already has a delivery. Retry the existing job if needed.')
            job=Job(event_id=event_id,**payload.model_dump());db.add(job);db.flush()
            audit(db,event_id,user,'delivery.queued',job.id+' · '+visitor.name)
            return dict(id=job.id,status=job.status)
        return mutation(db,user,event_id,idempotency_key,'delivery',payload.model_dump(),operation)

@app.post('/api/events/{event_id}/deliveries/{job_id}/retry')
def retry(event_id:str,job_id:str,payload:Retry,request:Request,idempotency_key:str|None=Header(None)):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id,write=True)
        def operation():
            job=db.get(Job,job_id)
            if not job or job.event_id!=event_id:raise HTTPException(404,'Delivery not found')
            if job.status!='dead':raise HTTPException(409,'Only dead-letter deliveries can be retried manually.')
            job.status='pending';job.max_attempts+=3;job.available=now()
            if payload.recover_simulator:job.fail_until=job.attempts
            audit(db,event_id,user,'delivery.retry_requested',job.id+' · '+payload.reason)
            return dict(id=job.id,status=job.status)
        return mutation(db,user,event_id,idempotency_key,'retry:'+job_id,payload.model_dump(),operation)

@app.get('/api/events/{event_id}/audit')
def activity(event_id:str,request:Request):
    with Session() as db:
        membership(db,user_for(db,request),event_id)
        rows=db.scalars(select(Audit).where(Audit.event_id==event_id).order_by(Audit.created.desc()).limit(100))
        return [dict(id=r.id,actor=r.actor,action=r.action,detail=r.detail,created=r.created) for r in rows]

@app.post('/api/events/{event_id}/copilot')
def copilot(event_id:str,payload:Question,request:Request):
    started=time.perf_counter()
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id)
        role=membership(db,user,event_id).role
        if blocked(payload.question):
            answer,rows,tool,mode=REFUSAL,[],'unsupported','Workspace scope refusal'
        else:
            answer,rows,tool,mode=compose(db,event_id,user,role,payload.question,snapshot(db,event_id),use_model=os.getenv('EVENTOPS_AI_ENABLED','1')=='1')
        audit(db,event_id,user,'copilot.read',tool);db.commit()
        return dict(answer=answer,tool=tool,mode=mode,sources=rows,requires_confirmation=False,observed_at=now(),elapsed_seconds=round(time.perf_counter()-started,3),limitation='Answers use selected-event records or workspace documentation. Supported questions run automatically. Unclear wording may need clarification; unavailable data is not inferred. No business-write tools or generated SQL are exposed.')

@app.get('/api/ai/status')
def model_status(request:Request):
    with Session() as db:user_for(db,request)
    return ai_status()

@app.get('/api/events/{event_id}/incidents')
def incident_workspace(event_id:str,request:Request):
    with Session() as db:
        membership(db,user_for(db,request),event_id)
        jobs=list(db.scalars(select(Job).where(Job.event_id==event_id,or_(Job.status=='dead',(Job.status=='processing') & (Job.lease_until<=now()),(Job.status=='pending') & (Job.attempts>=2))).order_by(Job.created.desc()).limit(30)))
        runs=list(db.scalars(select(Investigation).where(Investigation.event_id==event_id).order_by(Investigation.created.desc()).limit(12)))
        return dict(candidates=[dict(id=j.id,status=j.status,attempts=j.attempts,max_attempts=j.max_attempts,last_error=j.last_error,reason='Attempt budget exhausted' if j.status=='dead' else 'Worker lease expired' if j.status=='processing' else 'Repeated retries') for j in jobs],runs=[present(db,r) for r in runs],detection='Rules flag dead-letter jobs, expired processing leases and repeated retries. Investigation uses evidence and optional local AI.')

@app.post('/api/events/{event_id}/incidents/investigate',status_code=201)
def run_investigation(event_id:str,payload:IncidentQuestion,request:Request):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id)
        run=investigate(db,event_id,user,payload.question,payload.job_ids,use_model=os.getenv('EVENTOPS_AI_ENABLED','1')=='1')
        return present(db,run)

@app.get('/api/events/{event_id}/incidents/{run_id}')
def read_investigation(event_id:str,run_id:str,request:Request):
    with Session() as db:
        membership(db,user_for(db,request),event_id)
        return present(db,scoped_run(db,event_id,run_id))

@app.post('/api/events/{event_id}/incidents/{run_id}/approve')
def approve_recovery(event_id:str,run_id:str,payload:Approval,request:Request,idempotency_key:str|None=Header(None)):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id,write=True)
        def operation():return approve(db,scoped_run(db,event_id,run_id),user,payload.reason,payload.action)
        return mutation(db,user,event_id,idempotency_key,'incident.approve:'+run_id,payload.model_dump(),operation)

@app.post('/api/events/{event_id}/incidents/demo',status_code=201)
def create_demo_incident(event_id:str,payload:DemoIncident,request:Request,idempotency_key:str|None=Header(None)):
    with Session() as db:
        user=user_for(db,request);membership(db,user,event_id,write=True)
        def operation():
            existing=db.scalar(select(Job).where(Job.event_id==event_id,Job.id.like('incident-demo-%'),Job.status.in_(['dead','pending','processing'])))
            if existing:return dict(job_id=existing.id,reused=True)
            suffix=uid();stamp=now()
            visitor=Visitor(event_id=event_id,name='Incident demo visitor '+suffix[:4],email='incident-demo-'+suffix+'@example.test')
            db.add(visitor);db.flush()
            job=Job(id='incident-demo-'+suffix,event_id=event_id,visitor_id=visitor.id,status='dead',attempts=3,max_attempts=3,fail_until=99,last_error='Simulated provider timeout',available=stamp,created=stamp)
            db.add(job);db.flush()
            for number in range(1,4):db.add(Attempt(job_id=job.id,number=number,outcome='simulated_timeout',created=stamp-40+number*10))
            audit(db,event_id,user,'incident.demo_created',job.id+' · synthetic timeout scenario; no external message sent')
            return dict(job_id=job.id,reused=False)
        return mutation(db,user,event_id,idempotency_key,'incident.demo',payload.model_dump(),operation)

DIST=ROOT/'web/dist'
if DIST.exists():
    app.mount('/assets',StaticFiles(directory=DIST/'assets'),name='assets')
@app.get('/')
def index():
    if not (DIST/'index.html').exists():return {'message':'Build the web client first; API reference at /docs.'}
    return FileResponse(DIST/'index.html')
