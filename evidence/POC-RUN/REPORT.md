# ผลรัน POC ในเครื่อง

- เวลา: 2026-12-08T10:49:53+00:00 · commit `5f70b02` (มีงานยังไม่ commit)
- สภาพแวดล้อม: Windows 11, Python 3.12.10
- คำสั่ง: `.venv/Scripts/python.exe scripts/run_poc.py` · ค่าใช้จ่าย 0 (ไม่เรียก API)
- เทสต์ทั้งหมด: 455/455 ผ่าน
- รายการตรวจ: PASS 49, FAIL 6, BLOCKED 19, NOT_RUN 7
- PASS หมายถึงผ่านเฉพาะขอบเขตของการตรวจนั้น ข้อมูลในเทสต์เป็นข้อมูลสมมติ
- สถานะใน `ssot/poc.yaml` ยังไม่เปลี่ยน

| POC | สถานะรวม | การตรวจที่ผ่าน |
|---|---|---|
| P00 Research and governance | BLOCKED | 1/2 |
| P01 Cloudflare sandbox | BLOCKED | 0/2 |
| P02 LINE and ingress | BLOCKED | 3/4 |
| P03 Knowledge studio | NOT_RUN | 2/3 |
| P04 Deterministic response gate | PASS | 4/4 |
| P05 OpenRouter baseline | NOT_RUN | 1/2 |
| P06 Context engine | PASS | 3/3 |
| P07 OCI local inference | BLOCKED | 0/1 |
| P08 Hybrid benchmark | BLOCKED | 0/1 |
| P09 Budget and privacy | BLOCKED | 3/4 |
| P10 40 UC release evaluation | BLOCKED | 1/2 |
| P11 PDF evidence fidelity | BLOCKED | 1/2 |
| P12 Reliability, security, load | BLOCKED | 3/4 |
| P13 Backup, recovery, handover | BLOCKED | 1/2 |
| P14 Portability | BLOCKED | 7/10 |
| P15 Orchestrator | BLOCKED | 9/11 |
| P16 Central configuration | BLOCKED | 9/12 |
| P17 Resource management | FAIL | 1/12 |

### P00 Research and governance
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| official docs, license, traceability | PASS | 2/2 กรณี |
| agency approval register | BLOCKED | รอการอนุมัติของหน่วยงาน (K-011) |

### P01 Cloudflare sandbox
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| deploy health, CPU | NOT_RUN | ทำแล้วรอบก่อน ดู evidence/P01 (ไม่ได้รันซ้ำในรอบนี้) |
| D1/R2 CRUD | BLOCKED | ยังไม่อนุมัติสร้าง D1/R2 |

### P02 LINE and ingress
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| raw and invalid signatures | PASS | 11/11 กรณี |
| dedupe and redelivery | PASS | 3/3 กรณี |
| reply timing, real LINE messages (this computer and tunnel) | PASS | 47 ข้อ: กลาง 0.34 s, p95 0.61 s, ช้าสุด 2.24 s |
| OCI authentication | BLOCKED | ยังไม่มีบัญชี OCI |

### P03 Knowledge studio
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| CRUD, versions, many references | PASS | 8/8 กรณี |
| publish and withdraw | PASS | 8/8 กรณี |
| studio screen and user tasks | NOT_RUN | ยังไม่มีหน้าจอ และยังไม่มีผู้เชี่ยวชาญทดลอง |

### P04 Deterministic response gate
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| exact approved text and citations | PASS | 8/8 กรณี |
| missing conditions | PASS | 2/2 กรณี |
| stale, or held as disputed (no automatic conflict detection) | PASS | 5/5 กรณี |
| calculator refusal | PASS | 40/40 กรณี |

### P05 OpenRouter baseline
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| structured output, negatives, privacy (mock) | PASS | 9/9 กรณี |
| compare 5 eligible models | NOT_RUN | เทียบจริงแล้วเพียงบางโมเดล ดู evidence/POC-QA/AI_BENCHMARK.md |

### P06 Context engine
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| 10/50/100 turns, isolation, token growth | PASS | 3/3 กรณี |
| switch, correction, hypothetical, reset | PASS | 5/5 กรณี |
| model switch | PASS | 1/1 กรณี |

### P07 OCI local inference
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| ARM64 FastText/E5 | BLOCKED | ยังไม่มีบัญชี OCI |

### P08 Hybrid benchmark
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| local offload vs baseline | BLOCKED | ยังไม่อนุมัติดาวน์โหลดโมเดลค้นด้วยความหมาย และไม่มี OCI |

### P09 Budget and privacy
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| parallel reservations | PASS | 2/2 กรณี |
| price ceiling, retries, credit exhausted | PASS | 7/7 กรณี |
| redaction | PASS | 3/3 กรณี |
| provider allowlist | BLOCKED | รอรายชื่อผู้ให้บริการที่อนุมัติ (D-03) |

### P10 40 UC release evaluation
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| 40 UC on synthetic data | PASS | 42/42 กรณี |
| golden 1000 with independent labels | BLOCKED | ต้องมีผู้ติดป้ายอิสระและคำตอบรับรอง (K-012) |

### P11 PDF evidence fidelity
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| quote and answer found in the source text (real documents) | PASS | ข้อที่ใช้ตอบ 143 ข้อ ปัญหา 0 (ไม่นับข้อที่พักไว้ 20 ข้อ) |
| page numbers, scanned or garbled files | BLOCKED | ต้องให้ผู้เชี่ยวชาญตรวจกับหน้าต้นฉบับ |

### P12 Reliability, security, load
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| auth, isolation, secret scan, recovery | PASS | 7/7 กรณี |
| 10,000 requests from 8 senders, one engine turn at a time, no AI | PASS | ผิดพลาด 0/10000, 56 คำขอ/วินาที, p50 144 ms, p95 171 ms, สูงสุด 385 ms |
| simultaneous messages of one user | PASS | 1/1 กรณี |
| 100k volume, OCI loss, D1 quota, security test | BLOCKED | ต้องมีทรัพยากรจริงและการอนุมัติ |

### P13 Backup, recovery, handover
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| local backup, restore elsewhere, release rollback | PASS | 2/2 กรณี |
| D1/R2 restore, rebuild OCI, operator walkthrough | BLOCKED | ยังไม่มีทรัพยากรและผู้ดูแล |

### P14 Portability
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| PT-01 core outside Workers | PASS | 1/1 กรณี |
| PT-02 local AI outside Oracle | BLOCKED | ยังไม่มีโมเดลในเครื่อง |
| PT-03 switch AI provider without state loss | PASS | 1/1 กรณี |
| PT-04 export/import database (SQLite file) | PASS | 1/1 กรณี |
| PT-05 PDF SHA-256 | PASS | 18 ไฟล์, ไม่ตรง 0 |
| PT-06 preserve conversation state | PASS | 1/1 กรณี |
| PT-07 switch DB backend | BLOCKED | ยังไม่อนุมัติสร้าง D1 |
| PT-08 40 UC on alternate runtime | NOT_RUN | ยังไม่ได้รันบน Workers |
| PT-09 rebuild from Git (tests on a fresh clone) | PASS | 444 passed in 21.96s |
| PT-10 failed migration rolls back | PASS | 1/1 กรณี |

### P15 Orchestrator
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| ORC-P-01 dispatch | PASS | 2/2 กรณี |
| ORC-P-02 dependency rules | PASS | 9/9 กรณี |
| ORC-P-03 replace local AI | BLOCKED | ยังไม่มีโมเดลในเครื่อง |
| ORC-P-04 switch provider mid-dialogue | PASS | 1/1 กรณี |
| ORC-P-05 Oracle outage fallback | BLOCKED | ยังไม่มี OCI (ทดสอบเพียง AI ภายนอกล่ม) |
| ORC-P-06 concurrent budget | PASS | 1/1 กรณี |
| ORC-P-07 duplicate event | PASS | 1/1 กรณี |
| ORC-P-08 recover interrupted work | PASS | 2/2 กรณี |
| ORC-P-09 trace correlation (one process) | PASS | 1/1 กรณี |
| ORC-P-10 alternate host (Ubuntu on WSL) | PASS | Windows 3.12.10 กับ Linux 3.14.4: ค่าตั้งและคำตอบตรงกัน |
| ORC-P-11 replay 40 UC | PASS | 40/40 กรณี |

### P16 Central configuration
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| CFG-P-01 change approved model | PASS | 1/1 กรณี |
| CFG-P-02 toggle local AI | BLOCKED | ยังไม่มีโมเดลในเครื่อง |
| CFG-P-03 enforce budget change | PASS | 1/1 กรณี |
| CFG-P-04 context token policy | NOT_RUN | ยังไม่มีค่าตั้งเรื่อง token ของบริบท |
| CFG-P-05 reject conflicting settings | PASS | 7/7 กรณี |
| CFG-P-06 version and rollback | PASS | 1/1 กรณี |
| CFG-P-07 export/import | PASS | 1/1 กรณี |
| CFG-P-08 cross-host (Ubuntu on WSL) | PASS | Windows 3.12.10 กับ Linux 3.14.4: ค่าตั้งและคำตอบตรงกัน |
| CFG-P-09 RBAC negative | PASS | 7/7 กรณี |
| CFG-P-10 concurrent change | PASS | 1/1 กรณี |
| CFG-P-11 secret leakage | PASS | 1/1 กรณี |
| CFG-P-12 nontechnical usability | BLOCKED | ต้องมีหน้าจอและผู้ใช้จริง |

### P17 Resource management
| การตรวจ | ผล | หลักฐาน/เหตุผล |
|---|---|---|
| RES-P-01 OCI CPU/RAM/disk | BLOCKED | ยังไม่มีบัญชี OCI (อ่านค่าเครื่องนี้ได้แล้ว) |
| RES-P-02 Cloudflare quota | BLOCKED | ยังไม่ได้เชื่อมต่อบัญชี แสดงเป็น UNKNOWN |
| RES-P-03 OpenRouter billed cost against our ledger (real) | FAIL | ผู้ให้บริการ 0.0328 USD, บัญชีเรา 0.0052 USD, ต่าง 0.0276 |
| RES-P-04 model status | FAIL | ไม่พบเทสต์: test_resources::test_missing_voice_model |
| RES-P-05 resource exhaustion | FAIL | ไม่พบเทสต์: test_resources::test_exhaustion_is_raised |
| RES-P-06 load/unload safe drain | FAIL | ไม่พบเทสต์: test_resources::test_unloaded_safely |
| RES-P-07 alert delivery | NOT_RUN | เตือนบนหน้าจอผู้ดูแลได้ ยังไม่มีช่องส่งออกที่อนุมัติ |
| RES-P-08 recovery/failover (speech process) | FAIL | ไม่พบเทสต์: test_voice::test_speech_process_answers, test_resources::test_unloaded_safely |
| RES-P-09 cross-host traces | NOT_RUN | ยังมีเครื่องให้บริการเครื่องเดียว |
| RES-P-10 monitoring overhead | PASS | 1/1 กรณี |
| RES-P-11 provider swap | FAIL | ไม่พบเทสต์: test_resources::test_source_can_be_replaced |
| RES-P-12 nontechnical dashboard usability | BLOCKED | ต้องมีผู้ใช้จริงทดลอง |
