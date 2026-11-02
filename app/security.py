import hashlib
import secrets
from fastapi import HTTPException, Request
from sqlalchemy import select
from .models import User, LoginSession, Membership, now

def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    digest=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
    return salt+':'+digest

def verify(password,stored):
    return secrets.compare_digest(password_hash(password,stored.split(':')[0]),stored)

def session_hash(token):return hashlib.sha256(token.encode()).hexdigest()

def user_for(db,request:Request):
    token=request.cookies.get('eventops_session','')
    auth=db.get(LoginSession,session_hash(token))
    if not auth or auth.expires<now():raise HTTPException(401,'Sign in to continue.')
    return db.get(User,auth.user_id)

def membership(db,user,event_id,write=False,admin=False):
    item=db.scalar(select(Membership).where(Membership.user_id==user.id,Membership.event_id==event_id))
    if not item:raise HTTPException(404,'Event not found.')
    if (write and item.role=='viewer') or (admin and item.role!='admin'):raise HTTPException(403,'Your role cannot perform this action.')
    return item
