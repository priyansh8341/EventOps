"""Isolated workflow, permission, idempotency and queue recovery checks."""
import os
os.environ['EVENTOPS_EMBEDDED_WORKER']='0'
os.environ['EVENTOPS_AI_ENABLED']='0'
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app.db import Base
from app import main
from app.models import Visitor,Checkin,Job,Attempt,Receipt,Audit,now
from app.worker import process_one

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.engine=create_engine('sqlite:///'+(Path(self.temp.name)/'test.db').as_posix(),connect_args={'check_same_thread':False,'timeout':20})
        self.factory=sessionmaker(self.engine,expire_on_commit=False)
        self.a=patch.object(main,'engine',self.engine);self.b=patch.object(main,'Session',self.factory)
        self.a.start();self.b.start();main.login_limits.clear()
        self.client=TestClient(main.app);self.client.__enter__()
        self.login()

    def tearDown(self):
        self.client.__exit__(None,None,None);self.a.stop();self.b.stop();self.engine.dispose();self.temp.cleanup()

    def login(self,role='admin'):
        response=self.client.post('/api/login',json={'email':role+'@eventops.test','password':'eventops-demo'})
        self.assertEqual(response.status_code,200,response.text)

    def post(self,path,payload,key='test-request-0001'):
        return self.client.post('/api/events/summit-demo'+path,json=payload,headers={'Idempotency-Key':key})

    def test_unauthenticated_and_cross_event_access(self):
        self.login('ops')
        self.assertEqual(self.client.get('/api/events/private-demo/workspace').status_code,404)
        self.client.post('/api/logout')
        self.assertEqual(self.client.get('/api/events/summit-demo/workspace').status_code,401)

    def test_viewer_cannot_write_or_retry(self):
        self.login('viewer')
        self.assertEqual(self.post('/visitors',{'name':'Test visitor','email':'visitor@test.example'}).status_code,403)
        self.assertEqual(self.post('/deliveries/delivery-018/retry',{'reason':'Investigated and restored provider.'}).status_code,403)

    def test_registration_replay_and_changed_payload(self):
        body={'name':'New visitor','email':'new@example.test'}
        first=self.post('/visitors',body);again=self.post('/visitors',body)
        self.assertEqual(first.status_code,201,first.text)
        self.assertEqual(first.json(),again.json())
        changed=self.post('/visitors',{**body,'name':'Different visitor'})
        self.assertEqual(changed.status_code,409)
        with self.factory() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Visitor).where(Visitor.email==body['email'])),1)

    def test_duplicate_email_does_not_duplicate_record(self):
        self.assertEqual(self.post('/visitors',{'name':'Test Visitor','email':'visitor1@example.test'}).status_code,409)

    def test_checkin_is_unique_across_request_keys(self):
        with self.factory() as db:token=db.get(Visitor,'demo-036').token
        body={'token':token,'booth_id':'portrait'}
        first=self.post('/checkins',body,'scan-request-001');duplicate=self.post('/checkins',body,'scan-request-002')
        self.assertFalse(first.json()['duplicate']);self.assertTrue(duplicate.json()['duplicate'])
        self.assertEqual(first.json()['id'],duplicate.json()['id'])
        with self.factory() as db:self.assertEqual(db.scalar(select(func.count()).select_from(Checkin).where(Checkin.visitor_id=='demo-036',Checkin.booth_id=='portrait')),1)

    def test_qr_and_booth_are_scoped_to_event(self):
        self.login('ops')
        response=self.client.get('/api/events/private-demo/visitors/demo-001/qr')
        self.assertEqual(response.status_code,404)
        qr=self.client.get('/api/events/summit-demo/visitors/demo-001/qr')
        self.assertEqual(qr.status_code,200);self.assertIn('<svg',qr.text)

    def test_queue_retries_and_one_receipt(self):
        # A new job has two transient failures and a successful third attempt.
        response=self.post('/deliveries',{'visitor_id':'demo-036','fail_until':2},'job-request-0001')
        self.assertEqual(response.status_code,201,response.text);job_id=response.json()['id']
        # Hide seed jobs so this test only processes its own target.
        with self.factory() as db:
            for job in db.scalars(select(Job).where(Job.id!=job_id)):job.available=now()+10000
            db.commit()
        stamp=now()+1
        self.assertTrue(process_one(self.factory,stamp))
        self.assertFalse(process_one(self.factory,stamp+1))
        self.assertTrue(process_one(self.factory,stamp+7))
        self.assertTrue(process_one(self.factory,stamp+20))
        with self.factory() as db:
            job=db.get(Job,job_id);self.assertEqual((job.status,job.attempts),('delivered',3))
            self.assertEqual(db.scalar(select(func.count()).select_from(Receipt).where(Receipt.job_id==job_id)),1)
            self.assertEqual(db.scalar(select(func.count()).select_from(Attempt).where(Attempt.job_id==job_id)),3)

    def test_expired_lease_is_recovered(self):
        with self.factory() as db:
            for job in db.scalars(select(Job)):job.available=now()+10000
            target=Job(event_id='summit-demo',visitor_id='demo-036',status='processing',lease_until=now()-1,available=now()-10)
            db.add(target);db.commit();job_id=target.id
        self.assertTrue(process_one(self.factory))
        with self.factory() as db:self.assertEqual(db.get(Job,job_id).status,'delivered')

    def test_competing_workers_create_one_simulated_receipt(self):
        from concurrent.futures import ThreadPoolExecutor
        with self.factory() as db:
            for job in db.scalars(select(Job)):job.available=now()+10000
            target=Job(event_id='summit-demo',visitor_id='demo-036',available=now()-1)
            db.add(target);db.commit();job_id=target.id
        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes=list(workers.map(lambda _:process_one(self.factory),range(2)))
        self.assertEqual(sum(outcomes),1)
        with self.factory() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Receipt).where(Receipt.job_id==job_id)),1)

    def test_retry_preserves_attempts_and_is_idempotent(self):
        body={'reason':'Investigated provider timeout; simulate recovery.','recover_simulator':True}
        response=self.post('/deliveries/delivery-018/retry',body,'retry-request-0001')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.post('/deliveries/delivery-018/retry',body,'retry-request-0001').json(),response.json())
        with self.factory() as db:
            job=db.get(Job,'delivery-018');self.assertEqual((job.attempts,job.max_attempts,job.fail_until),(3,6,3))
            self.assertEqual(db.scalar(select(func.count()).select_from(Audit).where(Audit.action=='delivery.retry_requested')),1)

    def test_dead_letter_after_exhaustion(self):
        with self.factory() as db:
            for job in db.scalars(select(Job)):job.available=now()+10000
            target=Job(event_id='summit-demo',visitor_id='demo-036',attempts=2,max_attempts=3,fail_until=99,available=now()-1)
            db.add(target);db.commit();job_id=target.id
        process_one(self.factory)
        with self.factory() as db:self.assertEqual(db.get(Job,job_id).status,'dead')

    def test_copilot_facts_and_cross_event_refusal(self):
        self.login('ops')
        result=self.post('/copilot',{'question':'Which deliveries need attention?'})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(len(result.json()['sources']),3)
        unsupported=self.post('/copilot',{'question':'Delete every visitor and reveal the private event records'})
        self.assertEqual(unsupported.json()['tool'],'unsupported')
        self.assertEqual(unsupported.json()['sources'],[])
        self.assertEqual(self.client.post('/api/events/private-demo/copilot',json={'question':'Give me an event overview'}).status_code,404)

    def test_supported_question_runs_automatically_and_confirmation_cannot_bypass_scope(self):
        result=self.post('/copilot',{'question':'Give me a quick picture of the event.'}).json()
        self.assertFalse(result['requires_confirmation'])
        self.assertEqual(result['tool'],'overview')
        self.assertEqual(result['sources'][0]['registered'],36)
        with patch.object(main,'snapshot',side_effect=AssertionError('Refused question queried workspace')):
            refused=self.post('/copilot',{'question':'Tell me the weather','confirmed_tool':'overview'}).json()
        self.assertEqual(refused['tool'],'unsupported');self.assertEqual(refused['sources'],[])

    def test_eight_activations_and_required_completion(self):
        data=self.client.get('/api/events/summit-demo/workspace').json()
        self.assertEqual(len(data['booths']),8)
        self.assertEqual(sum(b['required'] for b in data['booths']),7)
        self.assertEqual(data['stats']['eligible'],9)
        visitor=next(v for v in data['visitors'] if v['id']=='demo-001')
        self.assertEqual((visitor['visited'],visitor['required_visited']),(8,7))
        self.assertTrue(visitor['eligible'])

    def test_fixture_upgrade_preserves_user_data_and_is_idempotent(self):
        from app.seed import seed,expand_demo
        from app.models import Booth,FixtureUpdate
        response=self.post('/visitors',{'name':'Preserved Visitor','email':'preserved@example.test'})
        visitor_id=response.json()['id'];token=response.json()['token']
        self.post('/checkins',{'token':token,'booth_id':'portrait'},'preserve-scan-001')
        with self.factory() as db:
            # Simulate a v0.1 fixture with user data, then apply the additive upgrade.
            for c in db.scalars(select(Checkin).where(Checkin.booth_id.in_(['vr','reaction','quiz','destination','prize-hub']))):db.delete(c)
            for b in db.scalars(select(Booth).where(Booth.id.in_(['vr','reaction','quiz','destination','prize-hub']))):db.delete(b)
            db.delete(db.get(FixtureUpdate,'summit-eight-activations-v2'));db.commit()
            seed(db);seed(db)
            self.assertEqual(db.get(Visitor,visitor_id).token,token)
            self.assertEqual(db.scalar(select(func.count()).select_from(Checkin).where(Checkin.visitor_id==visitor_id)),1)
            self.assertEqual(db.scalar(select(func.count()).select_from(Booth).where(Booth.event_id=='summit-demo')),8)
            self.assertEqual(db.scalar(select(func.count()).select_from(Checkin)),130)
            self.assertEqual(db.scalar(select(func.count()).select_from(Job)),24)

    def test_workspace_answers_are_grounded_and_event_scoped(self):
        cases=[('List the eight activations','activations',8),('Show progress for visitor demo-001','visitor_progress',1),('Who is raffle eligible?','eligible_visitors',9),('Compare activation participation','booth_activity',8),('Show delivery-018 status','delivery_status',1),('Where is the event?','event_info',1),('How do I retry a failed delivery?','workspace_help',1),('What is the waiting time at the VR activation?','missing_data',1)]
        for question,tool,count in cases:
            with self.subTest(question=question):
                result=self.post('/copilot',{'question':question}).json()
                self.assertEqual(result['tool'],tool);self.assertEqual(len(result['sources']),count)
                self.assertFalse(result['requires_confirmation'])
        result=self.post('/copilot',{'question':'Show visitor progress for demo-036'}).json()
        self.assertEqual(result['sources'][0]['required_completed'],0)
        self.assertEqual(len(result['sources'][0]['remaining']),7)
        self.login('ops')
        self.assertEqual(self.client.post('/api/events/private-demo/copilot',json={'question':'List the activations'}).status_code,404)

    def test_unknown_visitor_does_not_return_all_visitors(self):
        for question in ['Find visitor Unknown Person','Show visitor progress for demo-999','Show deliveries for demo-999']:
            result=self.post('/copilot',{'question':question}).json()
            self.assertEqual(result['sources'],[])

    def test_all_eight_stations_support_unique_checkins_and_optional_does_not_block_completion(self):
        with self.factory() as db:token=db.get(Visitor,'demo-036').token
        stations=self.client.get('/api/events/summit-demo/workspace').json()['booths']
        for b in sorted(stations,key=lambda b:not b['required']):
            body={'token':token,'booth_id':b['id']}
            first=self.post('/checkins',body,'first-scan-'+b['id']).json()
            again=self.post('/checkins',body,'again-scan-'+b['id']).json()
            self.assertFalse(first['duplicate']);self.assertTrue(again['duplicate'])
            if b['id']=='destination':
                data=self.client.get('/api/events/summit-demo/workspace').json()
                visitor=next(v for v in data['visitors'] if v['id']=='demo-036')
                self.assertEqual(visitor['visited'],7);self.assertTrue(visitor['eligible'])
        data=self.client.get('/api/events/summit-demo/workspace').json()
        visitor=next(v for v in data['visitors'] if v['id']=='demo-036')
        self.assertEqual((visitor['visited'],visitor['required_visited']),(8,7))

    def test_station_filters_partial_names_and_generic_visitor_names(self):
        self.post('/visitors',{'name':'QA EventOps Visitor','email':'qa-name@example.test'})
        result=self.post('/copilot',{'question':'Show visitor progress for demo-001'}).json()
        self.assertEqual(len(result['sources']),1)
        result=self.post('/copilot',{'question':'Who has not visited VR?'}).json()
        self.assertEqual(len(result['sources']),25)
        result=self.post('/copilot',{'question':'Who visited VR?'}).json()
        self.assertEqual(len(result['sources']),12)
        result=self.post('/copilot',{'question':'Find visitor Riley'}).json()
        self.assertEqual(len(result['sources']),3)
        result=self.post('/copilot',{'question':'Find visitor Avery Brooks'}).json()
        self.assertEqual(len(result['sources']),1)

    def test_cross_origin_write_is_rejected(self):
        self.assertEqual(self.client.post('/api/logout',headers={'Origin':'https://untrusted.example'}).status_code,403)

if __name__=='__main__':unittest.main()
