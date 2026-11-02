# EventOps architecture

## Product path

React/TypeScript console -> FastAPI -> role/event membership -> SQLAlchemy -> SQLite locally or PostgreSQL configuration -> persistent visitors, booth check-ins, jobs, attempts, provider receipts and audit records.

The deployment unit is a modular monolith plus a separately runnable worker. A database-backed queue keeps the first build runnable without a Redis service. A future broker can replace dispatch without changing provider idempotency requirements.

## Correctness boundaries

Registration normalises email and has an event/email uniqueness constraint. Check-ins have a visitor/booth unique constraint. Mutations require an Idempotency-Key; its scope includes actor/event and its digest includes action/payload. The side effect and replay response commit together. Reuse with a different request is rejected.

Every event API resolves the authenticated user's membership before reading records. Nested resources are checked against the selected event, even for administrators who belong to more than one event. Viewer membership cannot perform operational writes. Passwords use scrypt, sessions store token hashes, and session cookies are HttpOnly/SameSite Strict. Public deployment requires different credentials, secure HTTPS cookies, stronger identity/rate limits and review of security settings.

## Delivery semantics

Jobs transition pending -> processing -> delivered, pending-with-backoff, or dead. Compare-and-set claims and expiring leases permit recovery. Attempt rows preserve history; receipt uniqueness prevents multiple simulated successes per job. Manual retry preserves history, extends the attempt budget and records an actor/reason. The recovery toggle changes simulator behaviour only.

The simulator's provider operation and receipt are in the same database transaction. A real remote send cannot be made atomic with a local commit: use a provider idempotency key and reconciliation before claiming equivalent behaviour.

## AI boundary

Supported requests use deterministic intent selection and event-scoped read-only answer composition. The catalogue describes eight demo activations. Visitor completion counts required stations separately from optional visits. Entity matching prioritises exact visitor IDs/emails/full names over partial names, and all entity candidates come only from the selected event.

Ollama may classify unfamiliar workspace wording, but uncertainty is restricted to a fixed capability/help response. It cannot supply facts, SQL, identifiers or writes, or choose a guessed factual query. This replaces the v0.1 model-suggestion confirmation flow: supported record queries now run automatically; unsupported requests are refused. The legacy confirmed_tool argument cannot bypass the scope gate. Audit logging is the assistant’s only technical write.

The first model-only experiments remain in evidence/. The v0.2 regression set checks rules and API composition with Ollama disabled. It does not establish general model accuracy or universal question coverage. Scope intent matching is a product policy; membership checks and scoped database queries enforce record isolation.

## Incident investigation and recovery

The investigator is a separate bounded workflow: rule detection -> selected-event evidence -> local LLM tool calls -> lexical playbook retrieval -> canonical symptom classification -> schema/evidence validation -> server-bound citations/proposal -> staff approval -> worker attempt -> receipt verification. `investigations` is an additive table holding immutable report/snapshot data and approval metadata. Existing operational tables are retained.

The model can request only two read-only tools with captured event/job scope. It has no recovery tool. A final small classification schema suits the installed llama3.2:3b model. Python computes final factual prose and approval eligibility. Recovery uses expiring snapshots, staff role checks, compare-and-set transitions and the existing idempotent transaction wrapper. Verification requires post-approval attempt/receipt evidence. Read the full contract and limits in docs/INVESTIGATOR.md.

## Additive fixture upgrade

A fixture_updates marker records the eight-station upgrade once. Existing operational data is retained. Added visits are limited to the original synthetic visitor ID/email pairs. No user-created visitor receives invented check-ins. Activation descriptions come from app/catalog.py, so this update does not alter the existing booths table. A SQLite backup of the local v0.1 database was created before restarting the upgraded app; runtime databases and backups are excluded from release archives.

## Next milestones

Validate PostgreSQL and schema migrations; add event/booth management and staff provisioning; add private media storage; integrate one real provider with idempotency and reconciliation; evaluate routing on a new independently labelled set; then test deployment, monitoring, load and recovery under realistic conditions. Keep synthetic tests distinct from customer usage.
