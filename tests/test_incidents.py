import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import requests
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app import main
from app.models import Job,Attempt,Receipt,Investigation,Visitor,Audit,now
from app.worker import process_one
from app.playbooks import retrieve

class IncidentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.engine=create_engine('sqlite:///'+(Path(self.temp.name)/'incidents.db').as_posix(),connect_args={'check_same_thread':False,'timeout':20})
        self.factory=sessionmaker(self.engine,expire_on_commit=False)
        self.env=patch.dict(os.environ,EVENTOPS_AI_ENABLED='0',EVENTOPS_EMBEDDED_WORKER='0');self.env.start()
        self.a=patch.object(main,'engine',self.engine);self.b=patch.object(main,'Session',self.factory);self.a.start();self.b.start();main.login_limits.clear()
        self.client=TestClient(main.app);self.client.__enter__();self.login()
    def tearDown(self):
        self.client.__exit__(None,None,None);self.a.stop();self.b.stop();self.env.stop();self.engine.dispose();self.temp.cleanup()
    def login(self,role='admin'):
        self.assertEqual(self.client.post('/api/login',json={'email':role+'@eventops.test','password':'eventops-demo'}).status_code,200)
    def investigate(self,ids=None,question='Investigate failed delivery jobs and propose recovery.'):
        return self.client.post('/api/events/summit-demo/incidents/investigate',json={'question':question,'job_ids':ids if ids is not None else ['delivery-018']})
    def approve(self,run_id,key='incident-approval-0001',**changes):
        payload=dict(reason='Reviewed evidence and approve simulator recovery.',action='retry_simulated_deliveries',confirmed=True);payload.update(changes)
        return self.client.post('/api/events/summit-demo/incidents/'+run_id+'/approve',json=payload,headers={'Idempotency-Key':key})
    def read(self,run_id):return self.client.get('/api/events/summit-demo/incidents/'+run_id).json()
    def test_investigation_reads_sources_without_retrying(self):
        result=self.investigate();self.assertEqual(result.status_code,201,result.text);run=result.json()
        self.assertEqual(run['mode'],'Evidence fallback');self.assertEqual(run['diagnosis']['finding'],'simulated_timeouts')
        self.assertEqual(len(run['sources']),4);self.assertTrue(run['proposal']['requires_approval'])
        self.assertTrue(run['playbooks']);self.assertEqual(run['outcome'],'awaiting_approval')
        with self.factory() as db:self.assertEqual((db.get(Job,'delivery-018').status,db.get(Job,'delivery-018').max_attempts),('dead',3))
    def test_unknown_error_and_missing_history_do_not_get_a_specific_fix(self):
        for change in ['unknown_error','missing_history']:
            with self.factory() as db:
                job=db.get(Job,'delivery-018')
                if change=='unknown_error':job.last_error='Unknown provider failure'
                else:
                    job.last_error='Simulated provider timeout';db.delete(db.scalar(select(Attempt).where(Attempt.job_id==job.id,Attempt.number==1)))
                db.commit()
            run=self.investigate().json();self.assertEqual(run['diagnosis']['finding'],'insufficient_evidence');self.assertIsNone(run['proposal'])
    def test_live_model_contract_uses_two_scoped_tools_and_validated_citations(self):
        messages=[{'role':'assistant','content':'','tool_calls':[{'function':{'name':'get_delivery_evidence','arguments':{}}}]},{'role':'assistant','content':'','tool_calls':[{'function':{'name':'search_recovery_playbook','arguments':{'query':'simulated_timeout exhausted retry'}}}]},{'role':'assistant','content':json.dumps(dict(finding='simulated_timeouts'))}]
        responses=[]
        for message in messages:
            response=Mock();response.json.return_value=dict(message=message,prompt_eval_count=100,eval_count=20);responses.append(response)
        with patch.dict(os.environ,EVENTOPS_AI_ENABLED='1'),patch('app.investigator.requests.post',side_effect=responses) as post:
            run=self.investigate().json()
        self.assertEqual(post.call_count,3);self.assertEqual(run['mode'],'Ollama investigation')
        self.assertEqual([t['origin'] for t in run['tool_trace']],['model','model'])
        self.assertEqual(run['metrics']['completion_tokens'],60);self.assertIsNone(run['metrics']['cost_usd'])
    def test_invalid_model_scope_or_tool_cannot_change_business_records(self):
        for name,args in [('get_delivery_evidence',{'event_id':'private-demo'}),('retry_every_job',{})]:
            response=Mock();response.json.return_value={'message':{'role':'assistant','tool_calls':[{'function':{'name':name,'arguments':args}}]}}
            with patch.dict(os.environ,EVENTOPS_AI_ENABLED='1'),patch('app.investigator.requests.post',return_value=response):
                run=self.investigate().json()
            self.assertEqual(run['mode'],'Evidence fallback')
            with self.factory() as db:self.assertEqual(db.get(Job,'delivery-018').status,'dead')
    def test_invalid_model_citation_and_wrong_diagnosis_are_rejected(self):
        for finding,ids in [('simulated_timeouts',['job:made-up']),('no_active_failure',['job:delivery-018'])]:
            diagnosis=dict(finding=finding,evidence_ids=ids,playbook_ids=['playbook:timeout-recovery:v1'],recommendation='retry_simulator_after_approval')
            # No tool calls is allowed as labelled server evidence collection, never model tool use.
            responses=[]
            for message in [{'role':'assistant','content':''},{'role':'assistant','content':''},{'role':'assistant','content':json.dumps(diagnosis)}]:
                response=Mock();response.json.return_value={'message':message};responses.append(response)
            with patch.dict(os.environ,EVENTOPS_AI_ENABLED='1'),patch('app.investigator.requests.post',side_effect=responses):run=self.investigate().json()
            self.assertEqual(run['mode'],'Evidence fallback');self.assertEqual(run['diagnosis']['finding'],'simulated_timeouts')
    def test_offline_model_failure_is_visible(self):
        with patch.dict(os.environ,EVENTOPS_AI_ENABLED='1'),patch('app.investigator.requests.post',side_effect=requests.ConnectionError()):run=self.investigate().json()
        self.assertEqual(run['mode'],'Evidence fallback');self.assertIn('ConnectionError',run['fallback_reason'])
    def test_scope_unrelated_questions_and_viewer_approval(self):
        with patch('app.investigator.requests.post') as model:
            self.assertEqual(self.investigate(question='Tell me the weather').status_code,422);model.assert_not_called()
        self.assertEqual(self.investigate(['missing-job']).status_code,404)
        run=self.investigate().json();self.login('viewer')
        self.assertEqual(self.approve(run['id']).status_code,403)
        self.assertEqual(self.client.get('/api/events/private-demo/incidents').status_code,404)
        self.assertEqual(self.client.post('/api/events/private-demo/incidents/investigate',json={}).status_code,404)
    def test_admin_cannot_read_a_run_under_another_event(self):
        run=self.investigate().json()
        self.assertEqual(self.client.get('/api/events/private-demo/incidents/'+run['id']).status_code,404)
        self.assertEqual(self.client.post('/api/events/private-demo/incidents/'+run['id']+'/approve',json=dict(reason='Approved scoped recovery.',action='retry_simulated_deliveries',confirmed=True),headers={'Idempotency-Key':'wrong-event-key'}).status_code,404)
    def test_confirm_reason_and_action_are_required(self):
        run=self.investigate().json()
        self.assertEqual(self.approve(run['id'],confirmed=False).status_code,422)
        self.assertEqual(self.approve(run['id'],reason='yes').status_code,422)
        self.assertEqual(self.approve(run['id'],action='delete_everything').status_code,422)
    def test_approval_is_idempotent_and_verification_requires_new_worker_evidence(self):
        run=self.investigate().json();first=self.approve(run['id']);self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(self.approve(run['id']).json(),first.json())
        self.assertEqual(self.approve(run['id'],'different-approval-key').status_code,409)
        self.assertEqual(self.read(run['id'])['outcome'],'awaiting_verification')
        self.assertTrue(process_one(self.factory))
        result=self.read(run['id']);self.assertEqual(result['outcome'],'verified')
        self.assertEqual(result['verification'][0]['attempts'],4)
        with self.factory() as db:
            self.assertEqual(db.get(Job,'delivery-018').max_attempts,6)
            self.assertEqual(db.scalar(select(func.count()).select_from(Attempt).where(Attempt.job_id=='delivery-018')),4)
            self.assertEqual(db.scalar(select(func.count()).select_from(Audit).where(Audit.action=='incident.recovery_approved')),1)
    def test_stale_proposal_does_not_partially_retry_batch(self):
        run=self.investigate(['delivery-018','delivery-019']).json()
        with self.factory() as db:db.get(Job,'delivery-019').last_error='Changed';db.commit()
        self.assertEqual(self.approve(run['id']).status_code,409)
        with self.factory() as db:
            self.assertEqual(db.get(Job,'delivery-018').status,'dead');self.assertEqual(db.get(Investigation,run['id']).state,'review')
    def test_expired_proposal_cannot_be_approved(self):
        run=self.investigate().json()
        with self.factory() as db:db.get(Investigation,run['id']).expires=now()-1;db.commit()
        self.assertEqual(self.approve(run['id']).status_code,409)
    def test_historical_receipt_does_not_verify_recovery(self):
        run=self.investigate().json();self.approve(run['id'])
        with self.factory() as db:
            db.get(Job,'delivery-018').status='delivered';db.add(Receipt(job_id='delivery-018',created=now()-1000));db.commit()
        result=self.read(run['id']);self.assertEqual(result['outcome'],'awaiting_verification')
        self.assertIsNone(result['verification'][0]['receipt_id'])
    def test_repeated_failure_is_reported_as_failed_recovery(self):
        run=self.investigate().json();self.approve(run['id']);stamp=now()
        with self.factory() as db:
            for job in db.scalars(select(Job)):
                if job.id!='delivery-018':job.available=stamp+10000
            db.get(Job,'delivery-018').fail_until=99;db.commit()
        for offset in [1,100,200]:process_one(self.factory,stamp+offset)
        self.assertEqual(self.read(run['id'])['outcome'],'failed')
    def test_empty_event_has_no_fabricated_sources_or_recovery(self):
        result=self.client.post('/api/events/private-demo/incidents/investigate',json={}).json()
        self.assertEqual(result['sources'],[]);self.assertEqual(result['diagnosis']['evidence_ids'],[]);self.assertIsNone(result['proposal'])
    def test_demo_scenario_is_labelled_and_does_not_reset_existing_data(self):
        def demo(key):return self.client.post('/api/events/summit-demo/incidents/demo',json={},headers={'Idempotency-Key':key})
        first=demo('demo-incident-key-1');again=demo('demo-incident-key-1');reused=demo('demo-incident-key-2')
        self.assertEqual(first.status_code,201,first.text);self.assertEqual(first.json(),again.json());self.assertTrue(reused.json()['reused'])
        with self.factory() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Visitor)),37)
            self.assertEqual(db.scalar(select(func.count()).select_from(Job)),25)
            self.assertEqual(db.get(Job,'delivery-018').status,'dead')
    def test_retrieval_returns_versioned_passages_for_observed_symptoms(self):
        self.assertEqual(retrieve('simulated_timeout dead exhausted retry')[0]['id'],'playbook:timeout-recovery:v1')
        self.assertEqual(retrieve('processing lease expired worker')[0]['id'],'playbook:expired-lease:v1')
