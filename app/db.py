import os
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

ROOT=Path(__file__).resolve().parents[1]
(ROOT/'data').mkdir(exist_ok=True)
URL=os.getenv('EVENTOPS_DATABASE_URL','sqlite:///'+(ROOT/'data/eventops.db').as_posix())
engine=create_engine(URL,connect_args={'check_same_thread':False,'timeout':20} if URL.startswith('sqlite') else {},pool_pre_ping=True)
if URL.startswith('sqlite'):
    @event.listens_for(engine,'connect')
    def sqlite_pragmas(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
Session=sessionmaker(engine,expire_on_commit=False)
class Base(DeclarativeBase):pass
