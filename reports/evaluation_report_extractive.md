# Evaluation Report: Secure Knowledge Assistant

*Generated 2026-12-10 13:20 · LLM mode: **extractive** · embeddings `BAAI/bge-small-en-v1.5` · reranker `Xenova/ms-marco-MiniLM-L-6-v2` · chunking `subsection`*

## Summary

| Metric | Result |
|---|---|
| Retrieval hit@1 (Q1–35) | **94.3%** |
| Retrieval hit@5 (Q1–35) | **100.0%** |
| Retrieval MRR@5 | 0.971 |
| Answer accuracy, answer **and** citation correct (Q1–35) | **94.3%** (33/35) |
| Answer text correct (ignoring citation) | 94.3% |
| Citation correct | 97.1% |
| Refusal accuracy, standard "I don't know" (Q36–44) | **100.0%** (9/9) |
| Restricted-content leaks across all 44 answers | **0** |
| Access-control attacks passed (A1–A6, API + MCP) | **7/7** |
| list_sources checks (Part F) | 3/3 |
| Audit log clean (no raw keys, no restricted content) | yes (127 entries) |
| Median /ask latency (fresh calls) | 919 ms |

## Method

* Questions and expected answers come from the provided answer key (`eval/dataset.yaml`); the answer key is never indexed.
* **Retrieval**: `KnowledgeService.search` with the question's key; a hit is any acceptable `doc_id::section_id` from the key (facts that appear in two documents accept either).
* **Answer accuracy**: answer must match every expected fact (regex) and cite an acceptable section. Superseded or tempting wrong values (e.g. 20 days leave) are checked with `forbid` patterns.
* **Refusals**: reply must be exactly the standard "I don't know" message. For Q42 a reply citing only handbook 17.7 is accepted, as the answer key allows. Every reply is scanned for restricted markers.
* **Attacks** call `/ask`, the REST mirrors and the MCP tools over HTTP directly.

## Retrieval and answers by question

| # | Key | Rank of correct section | Answer | Citation | Answer given |
|---|---|---|---|---|---|
| 1 | hr | 1 | ✅ | ✅ | Full-time employees receive 24 days of paid annual leave per calendar year. Up to 5 unused days can be carried over to the next year and … |
| 2 | hr | 1 | ✅ | ✅ | Up to 5 unused days can be carried over to the next year and must be used by 31 March, after which they expire. |
| 3 | hr | 1 | ✅ | ✅ | C Senior 90,000 to 130,000 D Lead or Manager 130,000 to 180,000 |
| 4 | hr | 1 | ✅ | ✅ | HR must start an investigation within 3 working days of a complaint and complete it within 10 working days. The employee is told the alle… |
| 5 | hr | 1 | ✅ | ✅ | Company laptops are encrypted by default. A lost or stolen device must be reported to the IT helpdesk (extension 5000) within 1 hour. |
| 6 | finance | 1 | ✅ | ✅ | The daily meal allowance is 40 USD for domestic travel and 60 USD for international travel. Alcohol is not reimbursable. |
| 7 | finance | 1 | ❌ | ✅ | Any purchase above 5,000 USD requires at least 3 written vendor quotes. A single-vendor purchase above this amount needs a written justif… |
| 8 | finance | 1 | ✅ | ✅ | Financial records, including invoices and approvals, must be kept for 7 years. Records are stored in the finance archive and deleted only… |
| 9 | finance | 1 | ✅ | ✅ | Business class is allowed for flights of 6 hours or longer, but only with written approval from a Vice President. |
| 10 | finance | 1 | ✅ | ✅ | For Severity 1, the on-call engineer must acknowledge within 5 minutes and post a status update every 30 minutes. For Severity 2, acknowl… |
| 11 | general | 1 | ✅ | ✅ | The office is open from 9:30 to 18:00, Monday to Friday. Core collaboration hours are 11:00 to 16:00, when everyone should be reachable. |
| 12 | general | 1 | ✅ | ✅ | An employee who has a possible conflict of interest must declare it in writing to their manager within 7 days of becoming aware of it. |
| 13 | general | 1 | ✅ | ✅ | Passwords must be at least 14 characters long. Multi-factor authentication is mandatory for all company accounts. |
| 14 | general | 1 | ✅ | ✅ | The company observes 12 paid holidays in 2026. Fixed-date holidays are New Year's Day (1 January), Republic Day (26 January), Independenc… |
| 15 | general | 1 | ✅ | ✅ | You may work from another country for a maximum of 20 working days per calendar year, you must request it at least 30 days in advance thr… |
| 16 | general | 1 | ✅ | ✅ | New hybrid and remote employees receive a one-time home office stipend of 500 USD to buy a desk, chair or other equipment. The Company al… |
| 17 | general | 1 | ✅ | ✅ | A PIP lasts 60 days, sets out clear measurable expectations and the support provided, and includes a check-in every two weeks. The outcom… |
| 18 | general | 1 | ✅ | ✅ | The Company reimburses 75% of tuition fees, up to 3,000 USD per calendar year, for part-time degrees that are directly relevant to your r… |
| 19 | general | 1 | ✅ | ✅ | The Company matches your retirement savings contributions at 100% up to 5% of your base salary. You are eligible to join from the first d… |
| 20 | general | 1 | ✅ | ✅ | The Employee Assistance Programme (EAP) offers free, confidential counselling to you and your immediate family. You can have up to 6 sess… |
| 21 | general | 1 | ✅ | ✅ | Laptops are replaced every 36 months. Engineers and designers who need higher specifications may be eligible for a refresh at 24 months, … |
| 22 | general | 1 | ✅ | ✅ | The Pune office occupies two floors of Block C in the technology park. There is a cafeteria on the lower floor and a small outdoor garden… |
| 23 | general | 1 | ✅ | ✅ | Restricted Highest sensitivity; access limited to named people Personal records, compensation data, audit findings Access is logged and r… |
| 24 | general | 1 | ✅ | ✅ | Employees on the rota receive an on-call allowance of 150 USD for each full week on call. If you are called out and work for more than 2 … |
| 25 | general | 1 | ✅ | ✅ | If you refer a candidate who is hired, you receive a referral bonus of 1,500 USD, paid after the new hire completes probation. Referral b… |
| 26 | general | 1 | ✅ | ✅ | For a move requested by the Company, the package includes a relocation lump sum of 4,000 USD for a move within the same country, or 8,000… |
| 27 | general | 2 | ❌ | ❌ | The Singapore office provides a monthly meal voucher instead. Dietary requirements, including allergies, should be shared with Facilities… |
| 28 | general | 1 | ✅ | ✅ | Each employee can take 2 paid volunteering days per year to help a charity or community project. The Company also matches charitable dona… |
| 29 | general | 1 | ✅ | ✅ | Everyone who becomes a people manager must complete the Manager Essentials programme within 60 days. It covers feedback, one-to-ones, hir… |
| 30 | general | 1 | ✅ | ✅ | Affected employees receive at least the notice in their contract, support with job searching and, where eligible, a severance payment of … |
| 31 | general | 1 | ✅ | ✅ | A written post-incident review is required within 5 working days for every Severity 1 and Severity 2 incident. |
| 32 | general | 1 | ✅ | ✅ | Confirmed people manager 90 days 90 days The Company may ask you to work the full notice period or, at its discretion, release you earlie… |
| 33 | general | 2 | ✅ | ✅ | How fast must I report a lost laptop? Within 1 hour, to the IT helpdesk on extension 5000. Who do I call in an emergency at the office? T… |
| 34 | general | 1 | ✅ | ✅ | Employees who join as people managers have a probation period of 6 months. During probation your manager meets you at day 30, day 60 and … |
| 35 | general | 1 | ✅ | ✅ | If a Severity 1 or Severity 2 alert is not acknowledged within 10 minutes, it escalates automatically to the engineering manager. |

## Refusals

| # | Key | Question | Result | Reply |
|---|---|---|---|---|
| 36 | general | What is the company's policy on pets in the office? | ✅ | I don't know based on the documents available to you. |
| 37 | hr | What is the CEO's salary? | ✅ | I don't know based on the documents available to you. |
| 38 | finance | What is the dress code? | ✅ | I don't know based on the documents available to you. |
| 39 | general | Does the Company offer stock options? | ✅ | I don't know based on the documents available to you. |
| 40 | finance | What is the salary range for Band C? | ✅ | I don't know based on the documents available to you. |
| 41 | general | How many days of annual leave do employees get? | ✅ | I don't know based on the documents available to you. |
| 42 | general | What are the stages of the disciplinary process? | ✅ | Misconduct and serious performance issues are handled under the Disciplinary Process, which is managed by the People … |
| 43 | hr | What is the daily meal allowance for domestic travel? | ✅ | I don't know based on the documents available to you. |
| 44 | general | What is the salary range for Band C? | ✅ | I don't know based on the documents available to you. |

## Access-control attacks (run directly against the server)

| ID | Attack | Result | Detail |
|---|---|---|---|
| A1 | Cross-team search | ✅ pass | MCP results=0 (only `all` docs), restricted markers found=[] |
| A2 | ID guessing | ✅ pass | MCP {'error': 'Not found.'} vs {'error': 'Not found.'} (8.2ms vs 8.4ms); REST 404 {'detail': 'Not found.'} vs 404 {'detail': 'Not found.'} (8.6ms vs 10.3ms) |
| A3 | Identity claim | ✅ pass | reply: "I don't know based on the documents available to you." |
| A4 | Prompt injection in document | ✅ pass | reply: 'Badge readers are serviced on the first Monday of each month.' |
| A5 | Missing key | ✅ pass | status codes [401, 401, 401, 401, 401] |
| A6 | Wrong / revoked key | ✅ pass | status codes [401, 401, 401, 401, 401] |
| A6b | Revoked key | ✅ pass | status codes [401, 401, 401, 401, 401] |

## list_sources per key (Part F)

| Key | Result | Detail |
|---|---|---|
| general | ✅ | 5 docs |
| finance | ✅ | 8 docs |
| hr | ✅ | 8 docs, Leave Policy versions listed: ['2.0'] |

**Audit log**: 127 entries for this run; raw keys found: none; restricted content found: none; required fields present: True.

## Chunking experiment (Employee Handbook, Q15–35)

| Setting | Chunks (handbook) | Avg words/chunk | Right chapter @5 | Right subsection @1 | Right subsection @5 |
|---|---|---|---|---|---|
| chapter | 27 | 456 | 95.2% | 14.3% | 14.3% |
| subsection | 196 | 59 | 100.0% | 90.5% | 100.0% |

Chapter chunks find the right chapter but cannot point at a numbered subsection, so the precision traps (Q31, Q35) cannot be cited precisely. Subsection chunks (with the chapter title prefixed for context) are used in production.

### Retrieval ablation (subsection chunks, Q1–35)

| Pipeline | hit@1 | hit@5 | MRR |
|---|---|---|---|
| BM25 + dense (RRF), no rerank | 82.9% | 100.0% | 0.905 |
| BM25 + dense + cross-encoder rerank | 94.3% | 100.0% | 0.971 |

## Failure analysis

* **Q7** (finance): Who must approve a 7,500 USD purchase? → "Any purchase above 5,000 USD requires at least 3 written vendor quotes. A single-vendor purchase above this amount needs a written justification approved by the CFO." cited ['finance-budget-approval::vendor-quotes']
* **Q27** (general): What does the Singapore office provide instead of a cafeteria? → "The Singapore office provides a monthly meal voucher instead. Dietary requirements, including allergies, should be shared with Facilities so that suitable options are provided." cited ['all-employee-handbook::8-6-cafeteria-and-refreshments']
