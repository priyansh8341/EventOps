# AI incident investigator · EventOps 0.3

## Demonstrate it locally

1. Start Ollama with the existing `llama3.2:3b` model available. No additional model download is required on this laptop. Start EventOps with `start.ps1`.
2. Open http://127.0.0.1:8010, sign in and choose **AI investigator**. Confirm **Ollama ready**.
3. Choose **Create demo incident**. This creates a labelled synthetic visitor and a simulator job with three recorded timeout attempts. It preserves the existing event records and reuses an unresolved demo job.
4. Choose **Investigate** on that job. Inspect the mode, source IDs, playbook passages, tool trace, token counts and latency.
5. Read the proposal, enter an approval reason and tick the confirmation. Choose **Approve simulator recovery** as operator or admin.
6. Watch verification move from awaiting receipt to verified. The job needs a new delivered attempt and receipt recorded after approval. Previously failed attempts remain visible.

A complete browser demo was executed on this laptop: real Ollama tool calls and classification, then approved simulator recovery from attempt 3 to 4 with a new receipt. Evidence screenshots and the captured report are in `evidence/`.

## What the model does

Rules detect dead-letter jobs, expired leases and repeated retries. The user selects an incident. A bounded workflow then asks Ollama to call `get_delivery_evidence` and `search_recovery_playbook`, one tool per stage. Tools have no event ID or SQL parameter: the authenticated event and selected job set are captured by the server. At most five jobs are investigated per run.

Playbook search uses BM25 lexical retrieval over five versioned local passages in `app/playbooks.py`. It is retrieval over a small curated corpus, not vector search, a user-uploaded document service or an internet search. Observed errors anchor the model's search query. The model receives tool results. A compact final classification prompt uses canonical observed facts; the final classification turn does not generate prose from the full playbook text.

The local model classifies the observed pattern into repeated simulated timeouts, expired lease, no active failure or insufficient evidence. A strict schema rejects extra fields. Python checks that classification against the recorded state. Python also binds citation IDs, writes the final factual explanation from templates and chooses the permitted proposal. The model cannot invent record IDs, choose an arbitrary recovery command or generate SQL. This is a constrained diagnostic workflow, not open-ended autonomous root-cause analysis.

Each trace distinguishes model-requested tools from server evidence collection if the model omitted a call. The report clearly labels **Ollama investigation** or **Evidence fallback**, retains the raw model classification and records whether it was accepted. Model failure never appears as successful AI reasoning. Unknown external causes remain explicitly unknown.

## Approval and verification

Investigation is read-only with respect to business records; it stores an investigation and an audit entry. Only operators/admins can approve. Approval requires a reason, explicit confirmation, the allowlisted action and an idempotency key. It is bound to an exact job snapshot and expires after 30 minutes. Changed evidence, an expired proposal or an already-approved run is rejected.

Only complete known simulated-timeout failures can receive the simulator recovery proposal. Approval preserves attempt history, increases the attempt budget by three, resets the simulator failure threshold to the baseline attempt count and queues work. Compare-and-set checks protect the job and proposal transitions. Jobs, approval, audit and idempotency response commit together.

Verification reads current state and requires a new delivered attempt above the baseline plus a receipt at or after approval. A historical receipt cannot verify this action. Re-exhausted retries show failed recovery. Polling continues while the investigator page is open; there is no scheduled background LLM monitor.

## Measured results and limits

The live eight-case challenge set produced **5/8 correct model classifications**. Three incorrect classifications were rejected; guarded reports and permitted proposals matched all eight cases. Median measured investigation latency was **4.266 seconds** on this run. See `evidence/incidents-live-v0.3.json`. These are small authored synthetic development cases, not independent production accuracy or universal safety claims. The earlier failed prompt-development runs motivated a smaller classification schema and clearer distinction between symptoms and external causes.

Token usage and local latency come from actual requests. API charge is not applicable to local inference; electricity and hardware cost are unmeasured, so cost is stored as null rather than a fabricated zero-dollar total. Model failures, timeouts and unavailable Ollama use visible deterministic fallback. Simultaneous local-model investigations in one API process are limited to one.

Delivery is still a local simulator. Real provider logs, monitoring, external messaging, production identity, distributed rate limiting and PostgreSQL/Docker execution remain future integration work. Browser QA covered the available narrow viewport.

## Reproduce checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe evaluate_incidents.py
.\.venv\Scripts\python.exe evaluate_incidents.py --live
```

The evaluation uses isolated temporary databases and does not reset the local workspace. `--live` calls the configured local Ollama model. Results will vary across models and hardware. Model classification accuracy is reported separately from guarded fallback correctness.

API integration follows Ollama's official [tool-calling](https://docs.ollama.com/capabilities/tool-calling) and [structured-output](https://docs.ollama.com/capabilities/structured-outputs) interfaces. Environment overrides: `EVENTOPS_MODEL`, `EVENTOPS_OLLAMA_URL`, `EVENTOPS_AI_ENABLED`; defaults use `llama3.2:3b` at localhost:11434 with AI enabled.
