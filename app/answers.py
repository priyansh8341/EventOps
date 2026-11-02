"""Read-only, event-scoped answer composition. No model-authored facts or SQL."""
import re
from datetime import datetime, timezone
from sqlalchemy import select
from .models import Audit, Event
from .copilot import route, normalise, blocked

REFUSAL='I can only answer questions about this EventOps workspace and the selected event. Please ask about activations, visitors, check-ins, completion, deliveries or workspace usage.'
HELP={
    'registration': 'To register a visitor, choose Register visitor and enter their name and email. The app creates a unique QR pass. Operators and admins can register; viewers can read records.',
    'checkin': 'Open a visitor’s QR pass in Visitors, choose Use in check-in, select an activation and record the visit. Repeating the same visitor/activation does not add another check-in. Camera scanning is not connected.',
    'retry': 'Open Deliveries, select Needs attention, then Review & retry. An operator or admin must enter a reason and confirm. The simulator preserves prior attempts and adds three to the attempt budget. The assistant cannot perform this action.',
    'eligibility': 'Raffle eligibility requires a recorded check-in at every required activation. The optional Prize & Raffle Hub does not count toward completion. Eligibility is tracked; raffle draws and prize redemption are not implemented.',
    'ai': 'EventOps has two AI paths. The workspace copilot uses rules and bounded optional Ollama help. The AI investigator uses local Ollama for two read-only tool calls and observed-pattern classification, retrieves versioned recovery playbooks, and shows evidence, tokens and latency. The server validates the diagnosis and binds citations and permitted recovery proposals. Staff must approve simulator recovery; a new attempt and receipt verify the outcome. Model mistakes use a labelled evidence fallback. AI portrait generation, video processing and VR gameplay are not connected.',
    'delivery': 'Delivery uses a local simulator with persistent jobs, attempt history, retry backoff and dead-letter recovery. No real email or WhatsApp messages or media files are sent.',
    'general': 'This workspace supports visitor registration and QR passes, activation check-ins, required-experience completion, simulated deliveries, staff activity and event-scoped questions. Ask for an event overview, activation comparison, a visitor’s progress, delivery status or recent activity. Unclear questions need a more specific workspace topic.',
}

def mentions(q,value):
    value=normalise(value)
    return bool(value and re.search(r'(?<!\w)'+re.escape(value)+r'(?!\w)',q))

def entities(question,data):
    q=normalise(question)
    generic={'visitor','eventops','user','staff','guest','attendee','demo','test'}
    visitors=[v for v in data['visitors'] if any(mentions(q,v[k]) for k in ('id','name','email'))]
    if not visitors:
        visitors=[v for v in data['visitors'] if any(len(part)>2 and part.casefold() not in generic and mentions(q,part) for part in v['name'].split())]
    booths=[b for b in data['booths'] if any(mentions(q,x) for x in [b['id'],b['name'],*b['aliases']])]
    return visitors,booths

def compose(db,event_id,user,role,question,data,use_model=True):
    if blocked(question):return REFUSAL,[], 'unsupported','Workspace scope refusal'
    selected,stations=entities(question,data)
    kind='visitor' if selected else 'activation' if stations else None
    tool,mode=route(question,use_model=use_model,entity_kind=kind)
    q=normalise(question);s=data['stats'];required=[b for b in data['booths'] if b['required']]
    event=db.get(Event,event_id)
    if tool=='unsupported':return REFUSAL,[],tool,mode
    if tool=='overview':
        rows=[dict(id='event:'+event_id,**s,activations=len(data['booths']),required_activations=len(required))]
        answer=f"{event.name}: {s['registered']} registered visitors, {len(data['booths'])} activations ({len(required)} required), {s['checkins']} check-ins and {s['eligible']} raffle-eligible visitors. Deliveries: {s['delivered']} delivered, {s['queued']} queued or processing, {s['attention']} needing attention."
    elif tool in {'activations','booth_activity'}:
        booths=stations or data['booths']
        if tool=='booth_activity':booths=sorted(booths,key=lambda b:(-b['count'],b['name']))
        rows=[dict(id='booth:'+b['id'],name=b['name'],checkins=b['count'],registered=s['registered'],participation_percent=round(100*b['count']/s['registered'],1) if s['registered'] else 0,required=b['required'],zone=b['zone'],kind=b['kind'],description=b['description']) for b in booths]
        answer='\n'.join(f"{b['name']} — {b['count']} check-ins; {'required' if b['required'] else 'optional'}; {b['zone']}."+((' '+b['description']) if tool=='activations' else '') for b in booths) or 'No activations are configured for this event.'
        if tool=='booth_activity' and rows:answer+='\nRanked by recorded participation. Check-in totals do not measure live queues, waiting times or experience quality.'
    elif tool in {'visitors','visitor_progress','incomplete_visits','eligible_visitors'}:
        visitors=selected or data['visitors']
        if tool=='incomplete_visits':
            visitors=[v for v in visitors if (any(b['id'] not in v['checked_booth_ids'] for b in stations) if stations else not v['eligible'])]
        if tool=='eligible_visitors':visitors=[v for v in visitors if v['eligible']]
        if tool in {'visitors','visitor_progress'} and stations and not selected and re.search(r'visited|visits',q):
            visitors=[v for v in visitors if all(b['id'] in v['checked_booth_ids'] for b in stations)]
        # An explicit lookup must never silently become an all-visitor listing.
        if not selected and (re.search(r'\bdemo-\d+|[\w.+-]+@[\w.-]+',q) or re.search(r'\b(find|lookup|look up|search for)\b',q)):
            visitors=[]
        rows=[]
        for v in visitors:
            visited=[b['name'] for b in data['booths'] if b['id'] in v['checked_booth_ids']]
            remaining=[b['name'] for b in required if b['id'] not in v['checked_booth_ids']]
            rows.append(dict(id='visitor:'+v['id'],name=v['name'],required_completed=v['required_visited'],required_total=len(required),eligible=v['eligible'],visited=visited,remaining=remaining))
        if not rows:answer='No matching visitors were found in the selected event.'
        else:
            answer=f"{len(rows)} matching visitor(s). Completion uses {len(required)} required activations.\n"
            answer+='\n'.join(f"{r['name']} ({r['id'].removeprefix('visitor:')}): {r['required_completed']}/{r['required_total']} required; {'raffle eligible' if r['eligible'] else 'in progress'}."+((' Remaining: '+', '.join(r['remaining'])+'.') if tool=='visitor_progress' and r['remaining'] else '') for r in rows[:12])
            if len(rows)>12:answer+=f"\nShowing 12 of {len(rows)} visitors; inspect the supporting records or search by visitor ID."
    elif tool in {'delivery_status','delivery_failures'}:
        jobs=data['jobs']
        explicit=re.findall(r'\bdelivery-\d+\b',q)
        if explicit:jobs=[j for j in jobs if j['id'] in explicit]
        elif selected:jobs=[j for j in jobs if j['visitor_id'] in {v['id'] for v in selected}]
        elif re.search(r'\bdemo-\d+|[\w.+-]+@[\w.-]+',q):jobs=[]
        if tool=='delivery_failures':jobs=[j for j in jobs if j['status']=='dead']
        rows=[dict(id='job:'+j['id'],visitor=j['name'],status=j['status'],attempts=j['attempts'],max_attempts=j['max_attempts'],last_error=j['last_error']) for j in jobs]
        answer=f"{len(rows)} matching {'dead-letter ' if tool=='delivery_failures' else ''}deliveries. "
        answer+='\n'+'\n'.join(f"{r['id'].removeprefix('job:')} · {r['visitor']}: {r['status']}, {r['attempts']}/{r['max_attempts']} attempts"+(f"; last recorded error: {r['last_error']}" if r['last_error'] else '')+'.' for r in rows[:12])
        if len(rows)>12:answer+=f'\nShowing 12 of {len(rows)} jobs; all matching jobs are in supporting records.'
        answer+='\nDelivery is simulated. No retry or external message was performed by the assistant.'
    elif tool=='activity':
        query=select(Audit).where(Audit.event_id==event_id,~Audit.action.like('copilot.%'))
        if re.search(r'retried|retry',q):query=query.where(Audit.action=='delivery.retry_requested')
        elif 'registered' in q:query=query.where(Audit.action=='visitor.registered')
        elif re.search(r'checked|check.?in',q):query=query.where(Audit.action=='visitor.checked_in')
        audit=list(db.scalars(query.order_by(Audit.created.desc()).limit(10)))
        rows=[dict(id='audit:'+r.id,actor=r.actor,action=r.action,detail=r.detail,created=r.created) for r in audit]
        answer='\n'.join(f"{datetime.fromtimestamp(r.created,timezone.utc).isoformat(timespec='seconds')} · {r.actor}: {r.action} — {r.detail}" for r in audit) or 'No matching staff activity is recorded for this event.'
    elif tool=='event_info':
        rows=[dict(id='event:'+event_id,name=event.name,venue=event.venue,starts_utc=datetime.fromtimestamp(event.starts,timezone.utc).isoformat(),current_user=user.name,current_role=role)]
        answer=f"Selected event: {event.name}. Venue: {event.venue}. Recorded start (demo fixture): {rows[0]['starts_utc']}. Your role: {role}. Viewers can read; operators and admins can register visitors, record check-ins and queue or retry simulated deliveries."
    elif tool=='missing_data':
        rows=[dict(id='guide:tracked-data',tracked='registrations, activation check-ins, completion, simulated delivery jobs and staff audit records')]
        answer='This workspace does not record the requested measurement or provide that capability. It tracks registrations, activation check-ins, completion, simulated delivery jobs and staff activity. Live waiting times, scores, revenue, predictions, generated media, raffle winners and prize redemption are unavailable.'
    else:
        topic='checkin' if re.search(r'qr|check.?in',q) else 'retry' if 'retry' in q else 'eligibility' if re.search(r'raffle|eligib',q) else 'ai' if re.search(r'\bai\b|ollama|copilot|assistant',q) else 'delivery' if re.search(r'deliver|send|integration|simulat',q) else 'registration' if re.search(r'register|registration',q) else 'general'
        answer=HELP[topic]
        if topic=='eligibility':answer+=f' The selected event currently has {len(required)} required activations and {s["eligible"]} eligible visitors.'
        rows=[dict(id='guide:'+topic,topic=topic,scope='EventOps local workspace')]
    return answer,rows,tool,mode
