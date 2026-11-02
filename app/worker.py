"""Durable database queue; external messaging is deliberately simulated."""
import time
from sqlalchemy import select, update, or_
from .db import Session
from .models import Job, Attempt, Receipt, Audit, now, uid

def process_one(factory=Session, clock=None):
    stamp=now() if clock is None else clock
    lease=uid()
    with factory() as db:
        # Expired processing leases are eligible again after a crash.
        eligible=or_((Job.status=='pending') & (Job.available<=stamp),
                     (Job.status=='processing') & (Job.lease_until<=stamp))
        job_id=db.scalar(select(Job.id).where(eligible).order_by(Job.available,Job.id).limit(1))
        if not job_id:return False
        claimed=db.execute(update(Job).where(Job.id==job_id,eligible).values(status='processing',lease_until=stamp+60,lease_token=lease))
        if claimed.rowcount!=1:
            db.rollback();return False
        db.commit()
    with factory() as db:
        job=db.get(Job,job_id)
        if job.lease_token!=lease or job.status!='processing':return False
        # The simulated provider and acknowledgement share one transaction.
        # A real remote provider would need its own persistent idempotency key.
        if db.get(Receipt,job_id):
            job.status='delivered';job.lease_until=0;db.commit();return True
        job.attempts+=1
        success=job.attempts>job.fail_until
        db.add(Attempt(job_id=job.id,number=job.attempts,outcome='delivered' if success else 'simulated_timeout',created=stamp))
        if success:
            db.add(Receipt(job_id=job.id,created=stamp));job.status='delivered';job.last_error=''
        else:
            job.last_error='Simulated provider timeout'
            job.status='dead' if job.attempts>=job.max_attempts else 'pending'
            job.available=stamp+min(60,2**job.attempts*3)
        job.lease_until=0
        db.add(Audit(event_id=job.event_id,actor='Delivery worker',action='delivery.'+job.status,detail='Job '+job.id+' · attempt '+str(job.attempts),created=stamp))
        db.commit()
    return True

if __name__=='__main__':
    from .db import Base,engine
    Base.metadata.create_all(engine)
    print('EventOps simulator worker running. No external messages are sent.',flush=True)
    while True:
        try:process_one()
        except Exception as exc:print('Worker error:',type(exc).__name__,flush=True)
        time.sleep(2)
