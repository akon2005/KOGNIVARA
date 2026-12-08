# KOGNIVARA — Dataset Documentation

## 1. Synthetic Organizational Corpus (`scripts/seed_demo.py`)
All demonstration documents are 100% synthetic, clearly flagged with `is_demo=True`, and contain no confidential real-world organizational records:

| Document | Format | Department | Visibility | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `Employee Leave Policy` | DOCX | HR | Organization | Annual/sick/parental leave rules |
| `Information Security Policy` (v1 & v2) | PDF | IT | Organization | MFA, encryption, incident SLA evolution (24h -> 4h) |
| `IT Incident Response Procedure` | PDF | IT | Department | Severity-1 triage & post-incident RCA |
| `Data Protection Policy` | TXT | IT | Organization | GDPR alignment & retention schedule |
| `Annual Operations Report 2026` | CSV | OPS | Organization | Quarterly SLA metrics & gap notes |
| `Finance Confidential Procurement Controls` | XLSX | FIN | Restricted | Spend approval tiers (cross-department isolation test) |
| `Project Management Guidelines` | TXT | RND | Department | 4-stage R&D lifecycle gates |

## 2. RAG Evaluation Benchmark Dataset (`backend/tests/eval_dataset.json`)
- **Total Queries:** 12 curated evaluation queries.
- **Answerable Queries (9):** Spanning factual HR (`q01`, `q02`), policy & encryption (`q03`, `q04`), procedural IT (`q05`), compliance (`q06`), tabular CSV (`q07`), restricted Finance (`q08`), and R&D guidelines (`q09`).
- **Unanswerable / Knowledge Gap Queries (3):** Disaster recovery RTO (`q10`), cryptocurrency treasury (`q11`), and Antarctica travel per-diem (`q12`), testing honest abstention.
