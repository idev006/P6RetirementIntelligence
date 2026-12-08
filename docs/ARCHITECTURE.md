# Architecture SSOT v1.1.0
ADR-016 through ADR-020 APPROVED. Runtime verification NOT_RUN.

## Logical layers and dependencies
Presentation → gateway → orchestration → application → domain. Intelligence implements application ports; adapters implement ports; infrastructure hosts adapters. Dependency arrows point inward; domain is independent of SDKs, UI, transport and storage. Governance is cross-cutting. No cyclic imports. Composition root wires implementations. Eight logical layers do not imply eight deployments.

## Workflow
Verify LINE signature and deduplicate → load durable session/config snapshot → resolve context → lexical/local AI candidates → external AI only if required, privacy-safe and reserved budget → deterministic eligibility/FAQ/evidence gate → atomically persist state and outbox → deliver exact approved answer or clarify/abstain. Never use model confidence alone. Retry bounded, preserve user isolation and provenance.

## Orchestrators
ORC-01 conversation; ORC-02 intelligence; ORC-03 knowledge; ORC-04 answer; ORC-05 background; ORC-06 resilience; ORC-07 configuration; ORC-08 operations. Start with simple functions/state machines; split only by demonstrated need. Events typed/versioned; critical outbox durable and idempotent. Configuration and operations cannot override quality, budget or privacy.

## Deployment profiles
PROD-01: Cloudflare Workers/D1/R2 + Oracle Docker FastAPI ARM64 + OpenRouter. PORT-01: Docker/FastAPI + SQLite or PostgreSQL + filesystem/S3-compatible objects + replaceable AI endpoints. DEV-01: local synthetic data/mock AI. Reference portability profile need not be continuously hosted. Migrate with versioned manifest, snapshot/export, checksum, staging replay, cutover and rollback. Keep model artifacts outside disposable OCI VM. Test ARM64/AMD64, actual runtime compatibility and restore. No paid scaling without approval.

## Configuration groups
CFG-01: General
CFG-02: Communication
CFG-03: Knowledge & FAQ
CFG-04: Local AI
CFG-05: External AI
CFG-06: Intelligence Routing
CFG-07: Context & Memory
CFG-08: Retrieval
CFG-09: Dialogue
CFG-10: Token Optimization
CFG-11: Budget & Cost
CFG-12: Quality Assurance
CFG-13: Security & Privacy
CFG-14: Infrastructure
CFG-15: Background Jobs
CFG-16: Backup & Recovery
CFG-17: Monitoring & Notification
CFG-18: User & Role Management

## Resource groups
RES-01: Compute
RES-02: Memory
RES-03: Storage
RES-04: Database
RES-05: Network
RES-06: Local AI
RES-07: External AI
RES-08: Financial
RES-09: Application
RES-10: Conversation
RES-11: Background Jobs
RES-12: Reliability

## Admin UX
Overview, Knowledge Studio, Conversation, AI Management, Resource Management, System Monitoring, Budget & Cost, Configuration Center, Security & Audit, Backup & Recovery. Thai labels, role-based visibility, status freshness, clear impact preview. Read-only monitoring by default; privileged audited operations with least privilege. Metrics unknown are not zero. Retention, 60s VM polling, 1–5min health, 15min database and hourly quota polls, 75% pressure warning and 90% spend warning are proposed tunables, not measured or approved service guarantees. Alert deduplication and hysteresis. No raw chat in metrics; no external AI for routine monitoring.

## POC subtests
PT-01: Run portable core outside Workers
PT-02: Move Local AI outside Oracle
PT-03: Switch AI provider without state loss
PT-04: Export/import database
PT-05: Verify PDF SHA-256
PT-06: Preserve conversation state
PT-07: Switch DB backend
PT-08: Replay all 40 UC on alternate runtime
PT-09: Rebuild from Git
PT-10: Rollback failed migration

ORC-P-01: Dispatch correct workflow
ORC-P-02: Enforce dependency rules
ORC-P-03: Replace Local AI
ORC-P-04: Switch provider mid-dialogue
ORC-P-05: Oracle outage fallback
ORC-P-06: Concurrent atomic budget
ORC-P-07: Duplicate event protection
ORC-P-08: Recover interrupted workflow
ORC-P-09: Trace correlation
ORC-P-10: Alternate-host workflow
ORC-P-11: Replay 40 UC

CFG-P-01: Change approved model
CFG-P-02: Toggle local AI
CFG-P-03: Enforce budget change
CFG-P-04: Context token policy
CFG-P-05: Reject conflicting settings
CFG-P-06: Version and rollback
CFG-P-07: Export/import
CFG-P-08: Cross-host configuration
CFG-P-09: RBAC negative tests
CFG-P-10: Concurrent config change
CFG-P-11: Secret leakage negative test
CFG-P-12: Nontechnical usability

RES-P-01: OCI CPU/RAM/disk
RES-P-02: Cloudflare quota
RES-P-03: OpenRouter billed token/cost reconciliation
RES-P-04: Model status
RES-P-05: Resource exhaustion
RES-P-06: Load/unload safe drain
RES-P-07: Alert delivery
RES-P-08: Recovery/failover
RES-P-09: Cross-host traces
RES-P-10: Monitoring overhead
RES-P-11: Provider swap
RES-P-12: Nontechnical dashboard usability
