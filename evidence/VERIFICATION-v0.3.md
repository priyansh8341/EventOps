# EventOps 0.3 verification

21 October 2026. Local Windows, Python 3.11.9, TypeScript/Vite and the installed Ollama llama3.2:3b model.

## Passed

- 41 isolated automated tests, including the original event workflows and 17 investigator tests. New checks cover read-only investigation, actual API schema/tool contracts with mocked responses, arbitrary tool/scope rejection, invalid model output, visible offline fallback, viewer approval denial, event isolation, explicit approval/reason, stale/expired proposals, atomic batch refusal, idempotent approval, preserved attempt history, verification requiring new evidence, failed recovery, labelled demo creation and lexical retrieval.
- Eight new synthetic incident challenge cases executed against the real local model. **Model classification: 5/8.** The three mismatches were rejected. Guarded final findings, grounded references and permitted proposal decisions matched all eight cases. Median measured investigation latency: 4.266 seconds. Business job records did not change during investigation. Raw findings and modes are retained in `incidents-live-v0.3.json`.
- The same eight scenarios passed the deterministic fallback policy check with AI disabled (`incidents-fallback-v0.3.json`). These fallback results are not model accuracy.
- TypeScript/Vite production build. Final browser document width and scroll width both 387 px; wide evidence tables scroll inside their own container.
- Browser demonstration: Ollama ready; create labelled demo incident; model called both get_delivery_evidence and search_recovery_playbook; accepted simulated-timeout classification with source/playbook IDs; actual measured 3 model requests, 1007 input tokens, 58 output tokens and 5.087 seconds for that run; staff checkbox/reason approval; job advanced from attempt 3 to 4 and obtained a new receipt; UI showed Recovery verified. Captured report: `investigator-demo-v0.3.json`.
- Every original local user, visitor, check-in, job, attempt, receipt and session row was preserved against the pre-0.3 backup. Browser QA added one clearly labelled synthetic incident visitor/job and its three failed plus one successful attempts. Source archives exclude databases, backups and sessions (`data-preservation-v0.3.json`).

## Interpretation and limits

The model requests read-only tools and classifies canonical observed facts. Python binds citations, factual prose and allowed actions, and validates the model's classification. The final classification prompt uses canonical facts; full playbook passages are returned in the earlier retrieval tool stage and shown to staff. Do not describe this as unrestricted autonomous reasoning, vector search or universal root-cause diagnosis.

The small challenge set is authored synthetic development evaluation, separate from initial timeout prompt tuning. It is not independent production accuracy. Three model mistakes demonstrate why the guard/fallback remains necessary. Earlier prompt-development runs also failed and led to a smaller schema and clearer symptom classification; no perfect model claim follows.

Recovery is available only for a known complete simulated-timeout pattern and requires operator/admin approval. Delivery is still simulated. Real provider integration, production identity, distributed deployment/concurrency validation and PostgreSQL/Docker execution remain future work. Browser review used the available narrow viewport; desktop-wide and physical-device reviews were not performed. Local API billing is not applicable; electricity/hardware costs are unmeasured, so cost is null.
