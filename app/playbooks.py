"""Versioned local recovery passages with BM25 lexical retrieval."""
import math
import re
from collections import Counter

PASSAGES=[
    dict(id='playbook:timeout-recovery:v1',title='Repeated simulated provider timeouts',text='A dead delivery with simulated_timeout attempts and last error Simulated provider timeout has exhausted its simulator attempt budget. This proves repeated simulated timeouts, not a real provider outage or network root cause. After operator or admin approval, a scoped simulator recovery may set fail_until to the current attempt count, add three to max_attempts and queue a retry. Preserve all previous attempts. Never retry an active or delivered job.',tags='timeout simulated_timeout dead exhausted retry failure delivery'),
    dict(id='playbook:verify-recovery:v1',title='Verify the outcome after approval',text='Queued is not recovered. Verify each approved job has a new delivered attempt after its baseline attempt count and a simulator receipt created at or after approval. A job still pending or processing is awaiting verification. A job that returns to dead is failed recovery. Historical receipts do not prove this recovery succeeded.',tags='verify recovery receipt delivered attempt outcome'),
    dict(id='playbook:expired-lease:v1',title='Expired worker lease',text='A processing delivery whose lease has expired may have been abandoned by a worker. Lease expiry alone does not identify the reason. The worker can reclaim expired processing leases automatically. Check worker activity and timestamps. Do not use a dead-letter retry action on an active processing job.',tags='processing lease expired worker crash stalled'),
    dict(id='playbook:insufficient-evidence:v1',title='Unknown or incomplete failure evidence',text='If attempt history is absent, errors are unknown or observations conflict, report insufficient evidence. Do not invent a network outage, invalid credential, recipient issue or external root cause. Obtain provider logs and worker telemetry before recommending a specific fix. No automated recovery proposal is allowed for unknown failure patterns.',tags='unknown missing history evidence insufficient error mixed'),
    dict(id='playbook:access-and-approval:v1',title='Scope and staff approval',text='Investigations can read only the selected event. Model tools are read-only and cannot supply event IDs, SQL or retry commands. Operators and admins may approve only the exact job set in an unexpired proposal. Recheck job status and attempt counts at approval. Viewer accounts cannot approve. Every approval needs a reason and an audit entry.',tags='scope permission approval stale idempotency safety'),
]

def tokens(text):return re.findall(r'[a-z0-9_]+',text.casefold())

def retrieve(query,limit=3):
    docs=[tokens(p['title']+' '+p['text']+' '+p['tags']) for p in PASSAGES]
    average=sum(map(len,docs))/len(docs);terms=set(tokens(query));scored=[]
    for passage,doc in zip(PASSAGES,docs):
        freq=Counter(doc);score=0.0
        for term in terms:
            n=sum(term in d for d in docs);f=freq[term]
            if f:score+=math.log(1+(len(docs)-n+.5)/(n+.5))*f*2.5/(f+1.5*(.25+.75*len(doc)/average))
        if score>0:scored.append(dict(**{k:v for k,v in passage.items() if k!='tags'},score=round(score,4)))
    return sorted(scored,key=lambda p:(-p['score'],p['id']))[:limit]
