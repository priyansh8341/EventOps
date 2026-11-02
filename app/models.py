from datetime import datetime, timezone
import secrets
from sqlalchemy import String, Integer, ForeignKey, UniqueConstraint, Text, Float
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base

def now():return datetime.now(timezone.utc).timestamp()
def uid():return secrets.token_hex(8)

class User(Base):
    __tablename__='users'
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    email:Mapped[str]=mapped_column(String,unique=True)
    name:Mapped[str]=mapped_column(String)
    password:Mapped[str]=mapped_column(String)

class FixtureUpdate(Base):
    __tablename__='fixture_updates'
    name:Mapped[str]=mapped_column(String,primary_key=True)
    created:Mapped[float]=mapped_column(Float,default=now)

class LoginSession(Base):
    __tablename__='sessions'
    token_hash:Mapped[str]=mapped_column(String,primary_key=True)
    user_id:Mapped[str]=mapped_column(ForeignKey('users.id'))
    expires:Mapped[float]=mapped_column(Float)

class Event(Base):
    __tablename__='events'
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    name:Mapped[str]=mapped_column(String)
    venue:Mapped[str]=mapped_column(String)
    starts:Mapped[float]=mapped_column(Float,default=now)

class Membership(Base):
    __tablename__='memberships'
    __table_args__=(UniqueConstraint('user_id','event_id'),)
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    user_id:Mapped[str]=mapped_column(ForeignKey('users.id'))
    event_id:Mapped[str]=mapped_column(ForeignKey('events.id'))
    role:Mapped[str]=mapped_column(String)

class Booth(Base):
    __tablename__='booths'
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    event_id:Mapped[str]=mapped_column(ForeignKey('events.id'))
    name:Mapped[str]=mapped_column(String)
    required:Mapped[bool]=mapped_column(default=True)

class Visitor(Base):
    __tablename__='visitors'
    __table_args__=(UniqueConstraint('event_id','email'),)
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    event_id:Mapped[str]=mapped_column(ForeignKey('events.id'))
    name:Mapped[str]=mapped_column(String)
    email:Mapped[str]=mapped_column(String)
    token:Mapped[str]=mapped_column(String,unique=True,default=lambda:secrets.token_urlsafe(24))
    created:Mapped[float]=mapped_column(Float,default=now)

class Checkin(Base):
    __tablename__='checkins'
    __table_args__=(UniqueConstraint('visitor_id','booth_id'),)
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    visitor_id:Mapped[str]=mapped_column(ForeignKey('visitors.id'))
    booth_id:Mapped[str]=mapped_column(ForeignKey('booths.id'))
    created:Mapped[float]=mapped_column(Float,default=now)

class Job(Base):
    __tablename__='jobs'
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    event_id:Mapped[str]=mapped_column(ForeignKey('events.id'))
    visitor_id:Mapped[str]=mapped_column(ForeignKey('visitors.id'))
    status:Mapped[str]=mapped_column(String,default='pending',index=True)
    attempts:Mapped[int]=mapped_column(Integer,default=0)
    max_attempts:Mapped[int]=mapped_column(Integer,default=3)
    fail_until:Mapped[int]=mapped_column(Integer,default=0)
    available:Mapped[float]=mapped_column(Float,default=now,index=True)
    lease_until:Mapped[float]=mapped_column(Float,default=0)
    lease_token:Mapped[str]=mapped_column(String,default='')
    last_error:Mapped[str]=mapped_column(Text,default='')
    created:Mapped[float]=mapped_column(Float,default=now)

class Attempt(Base):
    __tablename__='attempts'
    __table_args__=(UniqueConstraint('job_id','number'),)
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    job_id:Mapped[str]=mapped_column(ForeignKey('jobs.id'))
    number:Mapped[int]=mapped_column(Integer)
    outcome:Mapped[str]=mapped_column(String)
    created:Mapped[float]=mapped_column(Float,default=now)

class Receipt(Base):
    __tablename__='receipts'
    job_id:Mapped[str]=mapped_column(ForeignKey('jobs.id'),primary_key=True)
    provider:Mapped[str]=mapped_column(String,default='local-simulator')
    created:Mapped[float]=mapped_column(Float,default=now)

class Audit(Base):
    __tablename__='audit'
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    event_id:Mapped[str]=mapped_column(ForeignKey('events.id'))
    actor:Mapped[str]=mapped_column(String)
    action:Mapped[str]=mapped_column(String)
    detail:Mapped[str]=mapped_column(Text)
    created:Mapped[float]=mapped_column(Float,default=now)

class Idempotency(Base):
    __tablename__='idempotency'
    key:Mapped[str]=mapped_column(String,primary_key=True)
    digest:Mapped[str]=mapped_column(String)
    response:Mapped[str]=mapped_column(Text)
    created:Mapped[float]=mapped_column(Float,default=now)

class Investigation(Base):
    __tablename__='investigations'
    id:Mapped[str]=mapped_column(String,primary_key=True,default=uid)
    event_id:Mapped[str]=mapped_column(ForeignKey('events.id'),index=True)
    actor:Mapped[str]=mapped_column(String)
    question:Mapped[str]=mapped_column(Text)
    report_json:Mapped[str]=mapped_column(Text)
    snapshot_json:Mapped[str]=mapped_column(Text)
    state:Mapped[str]=mapped_column(String,default='review')
    created:Mapped[float]=mapped_column(Float,default=now)
    expires:Mapped[float]=mapped_column(Float)
    approved_by:Mapped[str]=mapped_column(String,default='')
    approved_at:Mapped[float]=mapped_column(Float,default=0)
    approval_reason:Mapped[str]=mapped_column(Text,default='')
