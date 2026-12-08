# P6 Retirement Intelligence (P6-RI)
## Master Project Blueprint v1.1.0 — 2026-12-08
สถานะ: ADR-016–020 APPROVED; engineering baseline / POC pending; ไม่ใช่ production certification
Owner: MT (Approval & Decision Only) | Execution: Claude Code | Architecture/review: ChatGPT (บทบาทที่เสนอ ไม่ใช่ทีมงานที่เชื่อมต่ออัตโนมัติ)

## 1. Mission และขอบเขต
ระบบช่วยข้าราชการตำรวจใกล้เกษียณและเกษียณแล้วของ ภ.6 สอบถามด้วยภาษาไทยผ่าน LINE OA. กลุ่มผู้เกษียณใหม่ประมาณ 300–600 นายต่อปีเป็นสมมติฐานวางแผน ไม่ใช่จำนวนผู้ใช้พร้อมกัน. เป้าหมายคลัง 20 หมวด นำร่อง 4 หมวด 150 FAQ ที่มนุษย์รับรอง. หมวดนำร่องเสนอ บำเหน็จ/บำนาญ, บำเหน็จดำรงชีพ, กบข., รักษาพยาบาล; ให้ผู้เชี่ยวชาญยืนยัน taxonomy. เครื่องคำนวณสิทธิเป็นผลิตภัณฑ์แยก/ระยะต่อไปจนกว่าสูตรและ oracle ได้รับอนุมัติ. ไม่มีการเชื่อมฐานข้อมูลราชการอื่นใน MVP. ไม่มี generic RAG ที่สร้างข้อกฎหมายหรือคำตอบใหม่.

## 2. SSOT และการกำกับ
ADR-016–020 ได้รับอนุมัติโดย Owner; รายละเอียด ADR-017–020 ใน docs/adr และ docs/ARCHITECTURE.md. ADR-016: Cloudflare + Oracle Always Free + OpenRouter. เอกสารนี้เป็น baseline รวบรวมข้อหารือ; รายละเอียดเชิงวิศวกรรมและ KPI เป็นข้อเสนอที่ต้องพิสูจน์. ssot/requirements.yaml เป็นทะเบียน ID และเกณฑ์ทดสอบ; ssot/use_cases.yaml เป็นทะเบียน UC; ssot/poc.yaml เป็นทะเบียน POC. หากพบความขัดแย้ง ให้หยุดเฉพาะงานที่ได้รับผลกระทบ บันทึก ADR/change request; ห้ามแก้สิ่งที่ Owner ยืนยันเอง. แยกสถานะ PROPOSED, APPROVED, IMPLEMENTED, VERIFIED, BLOCKED; PASS ต้องมีหลักฐาน. ห้ามอ้างว่าการสร้างเอกสารเท่ากับการสร้างระบบ.

## 3. Requirements และ non-negotiables
- Human-verified FAQ: ผู้เชี่ยวชาญเป็นผู้เขียนคำถาม คำตอบ และเลือกข้อความจาก PDF ต้นฉบับเอง; AI สร้างได้เฉพาะ metadata สำหรับค้นหา ไม่สร้างหรือแก้คำตอบ/หลักฐาน. ส่งคำตอบที่เผยแพร่แล้วตรงต้นฉบับ พร้อมหลักฐานครบทุกชิ้น; split ข้อความโดยไม่ตัดสาระหรือเปลี่ยนความหมาย.
- ง่ายสำหรับเจ้าหน้าที่: 4 ส่วน หมวด คำถาม คำตอบ หลักฐาน. เลือก PDF จากทะเบียน คัดลอกข้อความมาวาง เพิ่มหลักฐานได้หลายชิ้น หลายฉบับ หลายหน้า ไม่ต้องนับพารากราฟ. เลขหน้า auto ถ้าพิสูจน์ได้; กรอก/ยืนยันเองได้ถ้าไม่พบ. PDF viewer เลือกข้อความและ OCR เป็น enhancement ไม่บังคับ MVP. ตรวจหลักฐานกับต้นฉบับโดยมนุษย์เมื่อเครื่องไม่ยืนยันได้. ไม่ปล่อยหลักฐานที่ยังไม่ตรวจสอบ.
- เข้าใจเจตจำนง ภาษาไทย ภาษาพูด คำย่อ คำผิด ประโยคปฏิเสธ หลายเจตจำนง บุคคลอ้างถึง เวลา เงื่อนไขและกรณีสมมติ. ความคล้ายของคำไม่ใช่หลักฐานว่าตรงเจตนา. เมื่อไม่ชัดให้ถามเพิ่มหรือส่งต่อ ไม่เดา.
- Context อยู่ในระบบ ไม่อยู่กับผู้ให้บริการโมเดล. แยกผู้ใช้/บทสนทนา แยกข้อเท็จจริงที่ผู้ใช้แจ้งจากข้ออนุมานและสถานการณ์สมมติ. รองรับ correction, topic switch, resume, reset. จำกัดการส่งประวัติให้ AI และดึงข้อความต้นทางเฉพาะเมื่อจำเป็น.
- Local AI ช่วยงานประจำ (อยู่บน infrastructure โครงการ ไม่ใช่ PC); OpenRouter ช่วยงานยาก; custom training optional. ห้ามผูก Core กับ model ID หรือ vendor SDK.
- เป้าหมายเริ่มฟรี; AI รวมไม่เกิน USD 10 ต่อเดือน รวมค่าธรรมเนียมและค่า inference ที่เกี่ยวข้องตามขอบเขตบัญชีโครงการ. Infrastructure แยกงบ, ยังไม่อนุมัติค่าใช้จ่ายเพิ่ม. ไม่เปิด PC 24/7. ไม่สร้าง workload ปลอมเพื่อหลบ idle policy.
- Owner อนุมัติเท่านั้น; Claude Code ดำเนินการภายใต้สิทธิจริง. ผู้เชี่ยวชาญมนุษย์รับรองเนื้อหา; AI ไม่สามารถทดแทนการรับรองนั้น.

## 4. Architecture
```mermaid
flowchart TD
  L[LINE OA] --> W[Cloudflare ingress / Python application]
  A[Admin Web] --> W
  W --> S[Conversation service + context compiler]
  S --> R[Intelligence router + retrieval]
  R --> O[Oracle ARM64 FastAPI Local AI]
  R --> E[OpenRouter adapter]
  S --> D[(D1 FAQ / state / ledger)]
  R --> D
  R --> G[Deterministic answer gate]
  G --> D
  G --> F[Response renderer]
  F --> L
  W --> P[(R2 PDF / backup)]
```
Modular monolith เป็นค่าเริ่มต้น; Oracle เป็น inference service แยกเท่านั้น. Ports: AIProvider, LocalIntelligence, FAQRepository, MemoryStore, EvidenceStore, BudgetLedger, Channel, Clock, AuditSink. Core ไม่มี import vendor SDK. Adapter contract tests และ feature flags; ไม่สร้าง microservice ที่ยังไม่ใช้. Cloudflare Worker ingress อาจต้องใช้ JS/TS wrapper บางส่วนหาก Python binding ไม่รองรับ; Python เป็นภาษาหลัก; ขออนุมัติหากเปลี่ยน runtime หลัก. ไม่ใช้ in-memory state เป็น SSOT.

### 4.1 Tech stack / deployment
| Layer | Selected / candidate | Gate |
|---|---|---|
| Public API / admin | Cloudflare Python Workers, HTML/CSS/JS | CPU/RAM/bindings POC |
| Persistent state | D1 SQL, indexed lookups | atomic writes, quota, restore |
| Evidence | R2 private objects, version/hash | access and retention |
| Local compute | Oracle Always Free Ampere A1, Ubuntu ARM64, Docker, FastAPI | capacity, ARM64, latency |
| Local models | FastText classifier (ต้องฝึก); E5 small Thai 34.2M candidate; Qwen3-0.6B quantized optional | license, benchmarks, cost |
| External | OpenRouter HTTPS, approved exact model/provider | structured output, privacy, price |
| Search | normalized Thai lexical/character n-gram baseline; semantic top-k | retrieval recall |
| Tests | pytest, contract fixtures, load/replay scripts | deterministic oracle |
| Delivery | GitHub (current repository public; no confidential data), GitHub Actions, scoped deploy secrets | CI and manual prod gate |
| Operations | Docker pinned digest, systemd/cron, IaC, health monitor | rebuild and restore |
Oracle entitlement target 2 OCPU/12 GB is planning assumption; official pages differ by tenancy/date. Verify console entitlement/home region and actual availability before provisioning; no paid upgrade. Oracle may reclaim idle VM; no synthetic keepalive to defeat policy. Stateless AI runtime with model artifacts and config outside VM; fallback on Cloudflare. Workers free CPU/RAM limits and D1 daily quota are real feasibility risks; verify with deployed tests, not desktop timing. If Cloudflare POC fails, propose bounded paid tier or revised runtime ADR, not silent upgrade.

### 4.2 Request flow and reliability
1. LINE webhook: verify HMAC over original raw bytes before parse, reject invalid signature, dedupe webhookEventId, handle redelivery/out-of-order, per-user state version/CAS. Durable inbox before ACK where feasible; design bounded processing within reply token lifetime, test actual LINE deadline and message limits. Queue/consumer or inline processing chosen by POC; avoid relying on unverified waitUntil duration. No automatic paid push fallback; safe short response if time expires. Never log reply token.
2. Normalize input safely (retain negation, original Thai text, timestamps); resolve session and pending questions; block prompt injection as untrusted data, enforce no tools/actions from user text.
3. Local retrieval/classification and compact context; only bypass external model for validated deterministic cases. Local model signals not authorization. If Oracle timeout, skip to external subject to budget; circuit breaker; finite retries.
4. OpenRouter gets minimized current question, selected facts and top-k FAQ question/eligibility metadata, not entire FAQ/PDF repository. Model returns typed intent proposal, candidate IDs and evidence of state changes. Validate schema, allowed enums, candidate IDs, source message IDs. Never trust self-reported confidence as sole gate.
5. Python validates entity/intent/conditions, approved version, effective dates, contradictions and full evidence. Unknown or missing condition => clarification. No matching approved FAQ => abstain. Multiple FAQ allowed only if each independently applicable, preserve each answer and citations; no generated synthesis. Calculator requires separate verified formula approval.
6. Commit state with version check, idempotent result and audit. Dedupe reply attempt, handle uncertain delivery without blind resend; trace correlation IDs. Output approved text and all references via LINE-compatible splitting or controlled evidence page, never silently truncate. No externally generated rights facts.

## 5. Canonical intelligence protocol
Input schema version, request_id (opaque), current message, relevant confirmed/asserted facts with provenance, pending clarification, selected recent utterances, candidate FAQ metadata (id/version/question/applicability), locale, effective date. Do not send LINE ID, citizen ID, bank info, phone, raw health history. Output example (illustrative IDs only):
```json
{"schema_version":"1.0","intents":[{"domain":"medical_benefits","intent":"eligibility","subject":"spouse","candidate_faq_ids":["FAQ-EXAMPLE"],"missing_fields":["retirement_status"]}],"context_action":"continue","fact_updates":[],"clarification_code":"ASK_RETIREMENT_STATUS","requires_clarification":true}
```
Fact update proposal: field, value, subject, scope(actual/hypothetical), assertion status, source message ID, effective timestamp, supersedes. Python checks allowed keys and source; invalid schema => bounded retry or abstain. Fixed clarification templates in Thai; no arbitrary tool calls. Multiple intents array; no answer_text field. Model registry pins model/provider/version, pricing snapshot, schema capability, test report, license, enabled flag; release and rollback by approval. No automatic change to untested model.

## 6. Context Intelligence and Token Control
Store working state, asserted facts, active/previous topics, pending questions, reference IDs and recent utterances, with TTL and explicit reset. Facts may be user-asserted, inferred, unknown, disputed, hypothetical; never convert inferred to confirmed or hypothetical to actual without evidence. Keep provenance and supersession; relative dates resolve at event time Asia/Bangkok. Context compiler picks mandatory facts first, then relevant previous messages by topic/recency/semantic retrieval, and FAQ metadata. Preserve ambiguity, contradictions and negation; retrieve additional history only as needed. Never recursively summarize away original facts. Context persists across model changes; stale FAQ references resolve to current approved version or explicit historical context. Session concurrency and tenant isolation are mandatory. Suggested TTL 30 days for conversation, 90 days for redacted audit; actual retention requires agency approval, deletion includes backups per retention schedule. Avoid storing raw personal details by default. No autonomous learning from raw chats.
Token targets: average input <=1500, output <=200, <=1.2 paid calls/message; context slice <=300 typical/1000 complex; these are measurement targets not hard limits overriding correctness. Count billed reasoning/cached tokens and retries. Cache only safe nonpersonal results keyed by normalized intent, context fingerprint, FAQ version, model/prompt version; invalidate on changes. Do not cache personal entitlement answers globally.

## 7. Knowledge Studio and data design
UX: Thai, large font, keyboard-friendly, clear save draft/publish workflow, four fields, document picker, add/remove quote, paste directly, preview, autosave, error recovery, search/edit/withdraw. Separate expert/editor/reviewer/admin roles; human review before publish, maker-checker where feasible. No AI rewrite. Proposed usability POC: 5 representative staff, 90% complete sample independently, median <=3 minutes once answer prepared; test target not achieved result.
Entities (logical schema, migrations pending):
- documents(id,title,issuer); document_versions(id,document_id,hash,object_key,published_at,effective_from/to,status)
- document_evidence(id,document_version_id,quote_exact,page_locator,verification_method,verified_by,verified_at,hash); optional bounding box; page locator distinguishes PDF index/printed page, no required paragraph number.
- faq_items(id,category_id); faq_versions(id,faq_id,question,answer_exact,applicability_schema,status,effective_from/to,author,reviewer,content_hash)
- faq_references(faq_version_id,evidence_id,display_order,role) many-to-many; every published version has >=1 verified evidence. Multiple pages/quotes/documents supported.
- faq_search_metadata(faq_version_id,keywords,aliases,intents,embedding_model,index_version); separate from content; validate generated aliases.
- conversation_sessions(id,pseudonymous_user_key,version,expires_at); conversation_facts, topic_frames, pending_questions, messages_minimized, event_inbox, reply_attempts; scope each by user/session.
- ai_model_registry, usage_ledger, budget_reservations, audit_events, admin_users/roles, release_manifest.
Publish immutable snapshots atomically; draft/review/approved/published/withdrawn. Soft delete/rollback by new publication (not reactivating superseded law blindly). Document change triggers impact report and suspend invalid FAQ. Search index version ties to publication. Evidence quote matching normalizes whitespace only for comparison, stores original; ambiguous or scanned PDF needs human verification. Manual reference is MVP; OCR optional. Backup D1 and R2 plus model/config manifest outside OCI; verify restoration, access control and deletion. No real PDFs or personal data committed to GitHub.

## 8. Local AI strategy
FastText supervised classifier: train only on approved FAQ-derived variants, hard negatives, out-of-domain examples; Thai segmentation or character n-grams POC. Benchmark simple TF-IDF/logistic regression against FastText. E5 Thai candidate: verify repository/license/revision and compare original multilingual-e5-small; quantized ONNX if useful; query and passage embeddings same model/version/prefix conventions. Local semantic index is rebuildable, not authoritative. Qwen3-0.6B optional for structured extraction, no production requirement until measured improvement. No GPU or custom LLM training required MVP. If classifier training needed Claude Code performs, separate held-out families/sessions from training; human independent labels; no real PII, no unauthorized teacher outputs. Store artifact hashes, model versions, data manifest, seed, runtime, metrics; no model auto-promotion. Evaluate incremental value per component; do not install all three blindly. Local AI failure must not corrupt state or prevent safe fallback.

## 9. Security / PDPA / operations
- Approval of agency cloud usage, data controller/processor roles, lawful basis, notice, cross-border processing and provider terms before real data. No legal compliance certification implied. Data minimization and user deletion; human escalation channels must be agency-approved. No sensitive identifiers sent to OpenRouter; if redaction cannot ensure safety, do not send. Allowlist exact providers with acceptable retention/training policies, enforce routing; no silent fallback outside allowlist. Review logs and region for all services.
- TLS everywhere, authenticated CF-to-OCI requests (short-lived signed token/HMAC with timestamp, nonce, replay protection; mTLS/tunnel optional after POC); OCI firewall deny by default, private service endpoint or authenticated tunnel, no public model endpoint. Least privilege IAM, admin MFA, separate dev/staging/prod accounts/keys, secret storage, rotate keys; no credentials in repo or logs. Owner handles unavoidable account consent/MFA, never shares passwords in chat.
- Admin RBAC, CSRF/session controls, rate limit, sanitize output, parameterized SQL, safe PDF upload type/size scan, no public R2 bucket, audit publish/revoke/export. Prompt injection test, model output untrusted, no network/tool powers given to model. Security scans and dependency pinning/license review.
- Health/metrics: request ID, latency, route, token usage, FAQ IDs/versions, error codes, no raw PII. Alert on budget, OCI outage, D1 quota, latency, answer failure. Background jobs only legitimate work (index on updates, actual backup, health checks, tests when useful). Rebuild OCI via IaC/Docker; recovery depends on capacity. Safe degraded mode if both AI providers unavailable. RPO <=24h/RTO <=4h proposed for core restoration; test, do not guarantee OCI capacity. Runbook for outage, rollback, key rotation, restore, account handover.

## 10. Budget and scale
AI cash cap USD10/calendar month (Asia/Bangkok reporting), operating reservation target USD9 or lower after confirming fees/taxes. Include external generation/embedding/retries/reasoning and any incremental AI runtime charges; clarify whether existing infra costs attributed to AI before paid service. Core infrastructure Free First, no paid tier without owner approval. Track test and prod separately under same approved aggregate AI cap. Prepaid credits with auto-top-up off; provider API key cap where available; verify semantics/overshoot. Budget ledger atomic reservation before request based on conservative max tokens and price, reconcile actual usage, unresolved charges retain reservation, cap concurrent requests; fail closed if price unknown or ledger unavailable. Set max tokens/timeouts, approved models, no unbounded retries. Alert 50/75/90%; stop billable calls at available limit. Key cap alone not sufficient; no hard cap claim until concurrency tests.
Example only: input 1500, output 200, hypothetical $0.15/$0.47 per million => $0.000319/call, 10,000 calls $3.19 before fees. At 1.2 calls/message $3.828/10,000 messages. Actual tokenizer, retries, provider fees and model pricing measured. Compare all-OpenRouter baseline vs local assistance total cost. Load profiles 1k/10k/100k monthly messages, burst and 100-turn chats; no promised capacity. Review official quotas/prices on deployment day.

## 11. Acceptance and POC
Use ssot/use_cases.yaml (40 cases; calculator and external handoff conditional), ssot/poc.yaml (ordered work). Golden dataset target 1000 independently labeled examples including hard negatives, multi-turn, unknown, temporal, Thai typo, privacy and adversarial cases; synthetic dev examples not independent gold. Start with 30–50 representative FAQs and small fixture set; scale after expert approval. Compare baseline lexical + OpenRouter, then local classifier, then embedding, optional SLM. Track coverage and accuracy together to prevent abstain-all. Proposed release gates: 100% exact approved text and citation completeness, zero critical wrong answers/PII leaks/cross-user contamination in test, >=98% intent/context, >=99% retrieval recall@5, >=95% answer coverage on in-scope answerable tests, 100% FAQ selection among answered on release suite. Finite suite does not imply real-world perfection. P95 latency target proposed <=8s end-to-end normal, subject to LINE reply deadline; test actual. Report confidence intervals and denominator, confusion matrix, false accept/abstain, total token and cost, CPU/RAM, cold starts, fallback. No tuning on held-out test; new held-out suite after exposure. Human independent reviewer required for authoritative content.

## 12. Execution roadmap and approval gates
G0 baseline: ingest SSOT, repo discovery, create private dev branch only with permission, no real data. G1 research: verify official quota, license, compatibility, privacy, region, cost; document alternatives. G2 feasibility: mock tests then deployed POC on approved sandbox, no paid resource; report BLOCKED if credentials/OCI capacity absent. G3 MVP: FAQ CRUD/review, D1/R2, LINE integration, retrieval + context + OpenRouter, Local AI POC, budgets, security. G4 quality: 40 UC traceability, expert validation, independent gold, restore, load and cost. G5 owner approval for production, model/policy selection and any expense; runbook/handover. Autonomous cycles bounded by resources, no repeated approvals for routine authorized dev fixes. Stop on irreversible action, spend, account access consent, privacy policy change, production, major ADR change; present recommendation, alternatives, evidence, cost, risk and one decision. Do not ask owner to write code/train/debug. If no tools, state BLOCKED, do not invent execution.

## 13. References / verification register (official docs retrieved 2026-12-08)
- Cloudflare Workers limits: https://developers.cloudflare.com/workers/platform/limits/ ; pricing: https://developers.cloudflare.com/workers/platform/pricing/ ; D1 pricing: https://developers.cloudflare.com/d1/platform/pricing/ ; spend limits: https://developers.cloudflare.com/workers/platform/spend-management/ (not global cap)
- Oracle Always Free: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm ; ARM: https://docs.oracle.com/en-us/iaas/Content/Compute/References/arm.htm (entitlement discrepancies require console confirmation)
- OpenRouter pricing: https://openrouter.ai/pricing ; privacy: https://openrouter.ai/privacy ; guardrails: https://openrouter.ai/docs/guides/features/guardrails/overview (plan availability must be tested)
- LINE webhook: https://developers.line.biz/en/docs/messaging-api/receiving-messages/ ; signature: https://developers.line.biz/en/docs/messaging-api/verify-webhook-signature/ ; API: https://developers.line.biz/en/reference/messaging-api/
- Candidate model references to verify before use: https://github.com/facebookresearch/fastText ; https://huggingface.co/alphaedge-ai/multilingual-e5-small-tha-32768 ; https://huggingface.co/Qwen/Qwen3-0.6B . Not independently benchmarked in this turn.

## 14. Current status and blockers
Only blueprint/SSOT prepared. GitHub repository exists; v1.1.0 documentation update; no live credentials, Oracle tenancy, LINE channel, approved PDF/FAQ corpus, independent golden labels, deployment, training or benchmark available in this task. All POCs NOT_RUN. Owner approval of ADR-016–020 does not authorize spending or production. Unknown actual infra entitlement, model accuracy, staff usability, agency privacy clearance. Decisions introduced here (TTL, RTO/RPO, latency, schema, four pilot categories, model routing, gates) are proposals; resolve during POC. No claim of future asynchronous work.

## 15. Approved architectural extension v1.1.0
### ADR-017 — Infrastructure Portability
- Core Python has no vendor SDK imports; enforce dependency direction
- Repository ports for database, evidence, memory and configuration
- Provider ports for local/external AI and channels
- OCI AI packaged in reproducible containers; verify ARM64 and AMD64
- Versioned export/import for FAQ, evidence, context and configuration
- Environment configuration separated from source; secrets provisioned separately
- Migration preserves IDs, versions, timestamps, hashes and privacy constraints
- IaC, restore, rollback and actual alternate-host deployment tested
Acceptance: P14 (NOT_RUN).

### ADR-018 — Layer-based Orchestrator
- Eight logical layers: presentation, gateway, orchestration, application, intelligence, domain, ports/adapters, infrastructure
- Master ORC-00 dispatches typed workflows; deterministic Python state machines
- ORC-01 conversation; ORC-02 intelligence; ORC-03 knowledge; ORC-04 answer; ORC-05 background; ORC-06 resilience; ORC-07 configuration; ORC-08 operations
- Domain depends on no adapters; application declares ports; composition root wires adapters
- Bounded retries/timeouts, circuit breakers, idempotency and persistent state
- Internal typed events; durable outbox for critical events; no reliance on in-memory delivery
- All paths enforce privacy, quality and atomic budget reservation; no LLM-driven workflow authority
Acceptance: P15 (NOT_RUN).

### ADR-019 — Centralized Configuration
- One versioned configuration registry with typed schema and dependency validation
- Group-based Thai Admin UI, Basic/Advanced/Engineering views with server-side RBAC
- Defaults in Git; runtime snapshots in repository; environment variables and secrets separate
- Preview impact, authorize, publish atomically, verify, audit and rollback
- Pin configuration version per request; no mixed versions; classify hot/reload/deploy/protected changes
- Approved model registry only; cannot disable quality/privacy gates or exceed USD10 cap
- Export/import nonsecret config with schema version; no secrets in UI exports or logs
- Profiles Standard, Economy, High Accuracy, Local AI Only, Emergency, Maintenance, Development, Testing
Acceptance: P16 (NOT_RUN).

### ADR-020 — System Resource Management & Observability
- Single Thai Control Center with summary, drill-down, alerts and timestamps
- Provider-neutral Resource Registry with quota, dependencies, lifecycle, version and health
- Metrics, structured logs, correlation traces and alerts; no raw PII or secrets
- Collect provider-supported metrics only; unsupported/stale values marked UNKNOWN/STALE
- Track CPU/RAM/disk on OCI, cloud quotas, DB usage, latency, errors, queues, AI token/cost and backup status
- Policy-controlled concurrency, backpressure, optional idle-model unload, circuit breaker and safe fallback
- No automatic paid scaling or synthetic load; distinguish monitoring cost and AI cost
- Lightweight collectors, aggregation, configurable retention and polling; use psutil on OCI; OTel-compatible schema
Acceptance: P17 (NOT_RUN).

See docs/ARCHITECTURE.md and ssot/architecture.yaml for canonical layer, orchestrator, group and deployment registries. These extend and supersede conflicting v1.0.0 details. Maintain 40 end-user UC; P14–P17 cover operational/architecture scenarios. Gate G4 requires actual migration, workflow, configuration and observability evidence. No approval of paid infrastructure or production.
