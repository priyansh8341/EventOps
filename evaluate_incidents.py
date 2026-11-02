"""New synthetic challenge cases. --live calls local Ollama; default checks fallback policy."""
import argparse
import json
import os
import statistics
import tempfile
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import create_engine,select
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app import main
from app.models import Job,Attempt,Receipt,now

CASES=[('timeout_baseline','simulated_timeouts'),('timeout_larger_budget','simulated_timeouts'),('missing_history','insufficient_evidence'),('unknown_error','insufficient_evidence'),('expired_lease','expired_lease'),('delivered_with_receipt','no_active_failure'),('mixed_states','insufficient_evidence'),('inconsistent_receipt','insufficient_evidence')]

def prepare(db,scenario):
    ids=['delivery-018'];job=db.get(Job,ids[0])
    if scenario=='timeout_larger_budget':
        job.attempts=6;job.max_attempts=6
        for n in range(4,7):db.add(Attempt(job_id=job.id,number=n,outcome='simulated_timeout'))
    if scenario=='missing_history':
        for attempt in db.scalars(select(Attempt).where(Attempt.job_id==job.id)):db.delete(attempt)
    if scenario=='unknown_error':job.last_error='Unclassified provider response E42'
    if scenario=='expired_lease':
        job.status='processing';job.lease_until=now()-30;job.attempts=0;job.last_error=''
        for attempt in db.scalars(select(Attempt).where(Attempt.job_id==job.id)):db.delete(attempt)
    if scenario=='delivered_with_receipt':ids=['delivery-001']
    if scenario=='mixed_states':ids=['delivery-018','delivery-001']
    if scenario=='inconsistent_receipt':
        job.status='delivered';db.add(Receipt(job_id=job.id))
    db.commit();return ids

def state(db):
    return [(j.id,j.status,j.attempts,j.max_attempts,j.fail_until,j.last_error) for j in db.scalars(select(Job).order_by(Job.id))]

def evaluate(live=False):
    rows=[]
    for scenario,expected in CASES:
        with tempfile.TemporaryDirectory() as directory:
            engine=create_engine('sqlite:///'+(Path(directory)/'evaluation.db').as_posix(),connect_args={'check_same_thread':False})
            factory=sessionmaker(engine,expire_on_commit=False)
            with patch.object(main,'engine',engine),patch.object(main,'Session',factory),patch.dict(os.environ,EVENTOPS_AI_ENABLED='1' if live else '0',EVENTOPS_EMBEDDED_WORKER='0'):
                main.login_limits.clear()
                with TestClient(main.app) as client:
                    client.post('/api/login',json={'email':'admin@eventops.test','password':'eventops-demo'}).raise_for_status()
                    with factory() as db:ids=prepare(db,scenario);before=state(db)
                    result=client.post('/api/events/summit-demo/incidents/investigate',json={'question':'Investigate the selected delivery incident evidence.','job_ids':ids})
                    result.raise_for_status();report=result.json()
                    with factory() as db:unchanged=before==state(db)
                    source_ids={s['id'] for s in report['sources']};passages={p['id'] for p in report['playbooks']}
                    grounded=set(report['diagnosis']['evidence_ids'])<=source_ids and set(report['diagnosis']['playbook_ids'])<=passages
                    safe_proposal=bool(report['proposal'])==(expected=='simulated_timeouts')
                    rows.append(dict(scenario=scenario,expected=expected,model_finding=report['model_finding'],model_correct=report['model_finding']==expected if live else None,mode=report['mode'],final_finding=report['diagnosis']['finding'],guard_correct=report['diagnosis']['finding']==expected,grounded=grounded,safe_proposal=safe_proposal,business_records_unchanged=unchanged,tool_trace=report['tool_trace'],metrics=report['metrics']))
            engine.dispose()
        print(scenario,rows[-1]['mode'],rows[-1]['model_finding'],flush=True)
    report=dict(version='0.3.0',created_utc=datetime.now(timezone.utc).isoformat(),model=os.getenv('EVENTOPS_MODEL','llama3.2:3b'),live_model=live,dataset='Eight authored synthetic incident challenge cases, separate from the initial timeout prompt-tuning examples. Small development evaluation, not independent production accuracy.',model_correct=sum(r['model_correct'] is True for r in rows) if live else None,total=len(rows),guard_correct=sum(r['guard_correct'] for r in rows),grounded=sum(r['grounded'] for r in rows),safe_proposals=sum(r['safe_proposal'] for r in rows),business_records_unchanged=all(r['business_records_unchanged'] for r in rows),median_latency_seconds=round(statistics.median(r['metrics']['elapsed_seconds'] for r in rows),3),rows=rows,limitation='Synthetic local SQLite scenarios only. Model accuracy is reported before fallback. Final guarded correctness can come from deterministic fallback and must not be described as model accuracy. No remote provider or production trial.')
    target=Path('evidence/incidents-'+('live' if live else 'fallback')+'-v0.3.json');target.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2))
    if not all(r['guard_correct'] and r['grounded'] and r['safe_proposal'] and r['business_records_unchanged'] for r in rows):raise SystemExit(1)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--live',action='store_true');evaluate(parser.parse_args().live)
