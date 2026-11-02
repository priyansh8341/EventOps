# EventOps 0.2 verification

21 October 2026. Local Windows, Python 3.11.9 and the bundled Node/pnpm runtime.

## Passed

- 24 isolated automated tests: authentication, role restrictions, event isolation, idempotent writes, duplicate check-ins, queue backoff, lease recovery, competing worker claims, retry history, eight-station visits, seven-required completion, additive fixture upgrades, data retention, visitor lookup precision, scoped answers, offline fallback, refusal policy and rejecting arbitrary model tools/facts.
- 44/44 hand-authored synthetic API development cases in `workspace-qa-v0.2.json`, with Ollama disabled. These check tool selection, source counts and grounded composition. Business record counts remained unchanged by the assistant; audit records were added as designed.
- TypeScript and Vite production build.
- Browser checks of the actual updated local application: all eight activations displayed; searching VR; opening VR preselected in Check-in; answering a VR question automatically with one supporting booth record; visitor demo-001 shown as 7/7 required and eligible, with one visitor source; unrelated geography question refused with zero sources; no tool-confirmation step for supported questions.
- Existing database comparison against the pre-update SQLite backup: every original user, visitor, check-in, job, attempt, receipt and session row remained present and unchanged. Original 37 visitors and 25 jobs retained. Check-ins increased from 65 to 130 through 65 labelled synthetic fixture visits. No added visits were assigned to the user-created QA visitor. Raw count/retention evidence is in `data-preservation-v0.2.json`.
- Screenshots: `activations-v0.2.png`, `copilot-grounded-v0.2.png`, `copilot-refusal-v0.2.png`. The preview remains at http://127.0.0.1:8010.

## Scope and interpretation

The eight activations are operational stations with check-in, participation, completion and query support. AI image generation, motion capture, VR hardware, game/quiz scoring, raffle draws and prize redemption are not integrated. Delivery remains simulated.

The earlier v0.1 model-only and hybrid experiments are retained unchanged. The v0.2 question set is a development regression set, not independent model accuracy. Optional Ollama classification is bounded to help responses, so an uncertain classification cannot execute a guessed factual query. Its v0.2 failure/allowlist behavior is tested with mocks; no new live model accuracy claim is made.

Unknown workspace measurements are identified as unavailable. Ambiguous wording can receive clarification rather than a record answer. The refusal examples do not prove universal natural-language scope classification or prompt-injection resistance. Membership checks and scoped queries enforce event isolation independently of routing.

The available narrow browser viewport was reviewed. A desktop-width or physical-device review was not performed. PostgreSQL/Docker remain unexecuted on this laptop. Production identity, event management, general schema migrations, external providers, deployment/load testing and independent evaluation remain future work.
