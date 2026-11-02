"""Synthetic demo fixture; no real registrations or messages."""
from sqlalchemy import select
from .models import User,Event,Membership,Booth,Visitor,Checkin,Job,Attempt,Receipt,Audit,FixtureUpdate,now
from .catalog import CATALOG

def expand_demo(db):
    """One-time additive fixture upgrade. Never invent visits for user registrations."""
    version='summit-eight-activations-v2'
    if db.get(FixtureUpdate,version) or not db.get(Event,'summit-demo'):return
    stamp=now()
    for item in CATALOG:
        if not db.get(Booth,item['id']):
            db.add(Booth(id=item['id'],event_id='summit-demo',name=item['name'],required=item['required']))
    db.flush()
    for booth_id,limit in [('vr',12),('reaction',18),('quiz',9),('destination',16),('prize-hub',10)]:
        for n in range(1,limit+1):
            visitor=db.get(Visitor,f'demo-{n:03d}')
            if not visitor or visitor.event_id!='summit-demo' or visitor.email!=f'visitor{n}@example.test':continue
            if not db.scalar(select(Checkin.id).where(Checkin.visitor_id==visitor.id,Checkin.booth_id==booth_id)):
                db.add(Checkin(visitor_id=visitor.id,booth_id=booth_id,created=stamp-(37-n)*60))
    db.add(FixtureUpdate(name=version))
    db.add(Audit(event_id='summit-demo',actor='Demo fixture',action='demo.expanded',detail='Eight activation stations: seven required and one optional. Added synthetic visits only for original demo visitors.'))
    db.commit()
from .security import password_hash

def seed(db):
    if db.scalar(select(User.id).limit(1)):
        expand_demo(db)
        return
    stamp=now()
    admin=User(email='admin@eventops.test',name='Alex Morgan',password=password_hash('eventops-demo'))
    ops=User(email='ops@eventops.test',name='Jordan Lee',password=password_hash('eventops-demo'))
    viewer=User(email='viewer@eventops.test',name='Sam Rivera',password=password_hash('eventops-demo'))
    event=Event(id='summit-demo',name='Future Forward Summit',venue='Dubai · Hall A',starts=stamp)
    private=Event(id='private-demo',name='Partner Roundtable',venue='Dubai · Private studio',starts=stamp)
    db.add_all([admin,ops,viewer,event,private]);db.flush()
    db.add_all([Membership(user_id=u.id,event_id=event.id,role=r) for u,r in [(admin,'admin'),(ops,'operator'),(viewer,'viewer')]])
    db.add(Membership(user_id=admin.id,event_id=private.id,role='admin'))
    booths=[Booth(id='portrait',event_id=event.id,name='AI Portrait Studio'),Booth(id='motion',event_id=event.id,name='Motion Experience'),Booth(id='discovery',event_id=event.id,name='Discovery Lab')]
    db.add_all(booths);db.flush()
    first=['Avery','Riley','Taylor','Casey','Morgan','Jamie','Drew','Cameron','Robin','Quinn','Hayden','Blake']
    last=['Brooks','Reed','Parker','Hayes','Lane','Bennett']
    for i in range(36):
        visitor=Visitor(id='demo-'+str(i+1).zfill(3),event_id=event.id,name=first[i%12]+' '+last[i//6],email=f'visitor{i+1}@example.test',created=stamp-(36-i)*150)
        db.add(visitor);db.flush()
        for j,limit in enumerate([29,21,14]):
            if i<limit:db.add(Checkin(visitor_id=visitor.id,booth_id=booths[j].id,created=stamp-(36-i)*90+j*15))
        if i<24:
            status='delivered' if i<17 else 'dead' if i<20 else 'pending'
            attempts=1 if i<17 else 3 if i<20 else 0
            job=Job(id='delivery-'+str(i+1).zfill(3),event_id=event.id,visitor_id=visitor.id,status=status,attempts=attempts,fail_until=99 if status=='dead' else 2 if i==23 else 0,available=stamp+120+i,created=stamp-(24-i)*110,last_error='Simulated provider timeout' if status=='dead' else '')
            db.add(job);db.flush()
            for n in range(1,attempts+1):db.add(Attempt(job_id=job.id,number=n,outcome='delivered' if status=='delivered' else 'simulated_timeout',created=job.created+n))
            if status=='delivered':db.add(Receipt(job_id=job.id,created=job.created+5))
    db.add(Audit(event_id=event.id,actor='Demo fixture',action='demo.initialised',detail='36 fictional visitors, 3 booths and simulated delivery history.',created=stamp))
    db.commit()
    expand_demo(db)
