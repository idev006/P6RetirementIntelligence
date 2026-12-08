# Claude Code execution contract — P6-RI
Read MASTER_BLUEPRINT.md and all ssot/*.yaml before doing anything. Treat user-approved ADR-016 as binding architecture direction; everything marked proposed is to be proven, not assumed. Owner MT approves/decides only. Do not require Owner to code, train or debug. Use CLI/API/MCP first; browser/computer use only if needed and permitted. Never bypass MFA, account consent, sandbox or permissions.

## First invocation
1. Inspect current repo and git status without overwriting; if none, propose/create private dev repo only with authorized access. Preserve existing work.
2. Validate SSOT files, build requirement-to-UC-to-POC traceability, create evidence directory and ADR register. Record environment and blockers. Do not create real cloud resources without scope/access approval.
3. Start P00 research and mock P01–P04 feasibility; use synthetic examples, no real personal data, no paid API. Verify live pricing/quotas and model licensing from official docs. Run actual tests; capture commands, timestamps, commit hashes, stdout/stderr, metrics, redacted artifacts.
4. Execute subsequent POCs only within approved scope; implement minimal vertical slice rather than scaffolding unused services. OpenRouter baseline first; local models incrementally. Stop if essential credential/agency approval missing, continue unrelated mock work.
5. Report decisions only when required. Never mark PASS absent reproducible evidence. Never promote unapproved FAQ/model or production deployment.

## Hard boundaries
AI never writes legal/benefit answers or citations. Human expert authors and verifies. Python delivers exact approved version and evidence. No personal data sent outside approved boundary. No paid service, auto-top-up, public repo, destructive cloud change, production or major ADR change without explicit approval. No fake utilization to avoid OCI reclaim. No indefinite retry loops. No real secrets in repo. If available tooling cannot do action, report BLOCKED, do not claim completion.

## Evidence report template
ID / status NOT_RUN|PASS|FAIL|BLOCKED; requirement IDs; environment and commit; exact command; expected; actual; artifact paths/hash; measured costs and tokens; limitations; next action. PASS is scoped to test. Decision report: problem, options, actual evidence, recommendation, maximum cost, risk, one clear approval request. Keep human-readable Thai summary. Independent expert approval cannot be simulated by another agent.
