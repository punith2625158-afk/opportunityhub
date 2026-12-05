# OpportunityHub

![CI](https://github.com/punith2625158-afk/opportunityhub/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![Dependencies](https://img.shields.io/badge/runtime_dependencies-0-16803c)

An eligibility-first student opportunity discovery and application workspace. The home page shows only open, freshly reviewed listings whose encoded requirements match the user's local profile. Unknown or failed requirements are excluded, not ranked as low-quality matches. The separate tracker preserves manual application records.

## v2.0 — Multi-source eligibility intelligence

- Greenhouse and Lever public employer boards, plus upcoming Codeforces contests. Retrieved items remain unreviewed candidates.
- National Scholarship Portal and MyGov official links, with a pasted-notice review workflow for sources without a supported public feed.
- Optional local Ollama AI extraction (set OPPORTUNITYHUB_MODEL to an installed model and start Ollama; select the AI option). Only public source text is sent to the fixed loopback endpoint. Evidence must occur in source text, and all AI suggestions still require review. Exact quotes do not guarantee correct interpretation.
- Complex alternatives: rules are mandatory AND clauses; any_of is a list of OR groups, each of which must have at least one satisfied clause. Unknown alternatives never become automatic passes unless another branch is satisfied. Example: any_of: [[CGPA >= 8 rule, experience >= 12 months rule]].
- Linked-source refresh compares SHA-256 hashes of normalized postings. Changes, disappearance and fetch failures withhold prior reviewed records. Unchanged snapshots do not renew human-review freshness. A reviewer must reapprove changed or stale listings.
- Local new-match and seven-day deadline alerts, with acknowledgment. No email/push delivery or external scheduler.
- Save up to 20 source subscriptions in the dashboard. Refresh scans these boards for new raw candidates, persists their latest snapshot, and rechecks linked reviewed records. Load scanned candidates from the separate source-review controls. Raw records are never automatically published. A failed source clears its candidate cache.
- Optional foreground source watcher: python refresh.py --interval 3600 (keep the process running). One-shot: python refresh.py. This scans saved subscriptions even if no listing has been reviewed yet. It does not run when the process is stopped.

Provider documentation: [Lever](https://github.com/lever/postings-api), [Codeforces](https://codeforces.com/apiHelp/methods), [Ollama](https://ollama.com/blog/structured-outputs). Scholarship and MyGov pages are official source links, not automatic live feeds. No claim of universal web coverage, automated legal eligibility or production readiness.

## Eligibility-first discovery (v1.3)

Open the home page, complete your profile, and import a catalog reviewed against official eligibility terms. Supported fields include degree, study year, graduation year, CGPA on a 10-point scale, country, state, age, experience, skills, enrollment and optional scholarship criteria. Missing details are unknown, not zero. Types, work modes and target-field tags are optional hard preferences. The source must supply matching tags when a user selects target fields. Work authorization uses explicit country lists; a generic boolean authorization rule is withheld as ambiguous.

The engine evaluates mandatory AND requirements and optional OR groups. A failed condition excludes the listing; missing profile values, an incomplete source review, unknown preferred work mode or a source review older than seven days suppress it. Expired and closed listings are excluded. The match card shows source links and rule evidence. There is no guarantee of acceptance or legal eligibility beyond the reviewed, encoded terms.

### Source discovery and catalog review

~~~bash
python eligibility.py discover COMPANY_BOARD_TOKEN --output data/review-candidates.json
python eligibility.py import data/reviewed-catalog.json
python eligibility.py matches
~~~

Use the source-discovery form on the home page or the CLI command. The discovery command reads the employer's public [Greenhouse Job Board API](https://docs.greenhouse.io/job-board) and saves raw job descriptions for review. It does not send profile data or infer eligibility from titles. The output is NOT a reviewed catalog. For scholarships, competitions and other sources, prepare reviewed records from official pages. A conservative extraction assistant proposes rules from supported explicit clauses; publication still requires full source review. Scholarship ingestion remains a manual official-notice workflow; linked employer and contest sources can be refreshed with the foreground watcher.

Each reviewed catalog record must contain title, company, kind, url, mode, reviewed, checked_on (ISO date), open, deadline (ISO date or null for a confirmed rolling listing), source_evidence and rules. Each rule contains field, op, value, evidence. Operators: min/max for numeric fields, eq for scalar fields, in for allowed text values, has_all for skills. Mark reviewed true only after checking all applicable terms and confirming the listing is open. An empty rule list requires explicit review that there are no restrictions. See examples/catalog.synthetic.json for the format; its fictional listing is deliberately ineligible. Unsupported compound conditions or qualifications must remain unreviewed rather than approximated. For authorization rules, use authorized_countries with has_all and explicit country names. Optional focus tags are source-reviewed and matched against the user's requested target fields; use consistent vocabulary. Job and internship work modes cannot be marked not_applicable.

Profile and catalog are stored locally in SQLite; do not upload real profile information to GitHub. The matching tests exercise exact thresholds, unknowns, stale data, preferences, atomic import and a mocked official-feed response. Live provider requests have not been validated here.

## v1.4 — Source-to-rule review workflow

Fetch a public Greenhouse board from the home page, choose a posting, and select Extract eligibility draft. The parser recognizes a narrow grammar for explicit 10-point CGPA, age, experience, graduation year, study year, income and enrollment conditions. It retains source excerpts and exposes every unrecognized line rather than treating them as unrestricted eligibility. Rule-based extraction needs no LLM or API key; optional local AI is available.

Review the original page and edit the proposed JSON record before confirming publication. Category, work mode, current open status, deadline, focus tags and unsupported restrictions must be manually checked. Drafts are closed/unreviewed by default; they cannot enter the eligible feed. The JSON review endpoint requires affirmative confirmation and non-placeholder source evidence. It trusts the local reviewer's judgment, not a cryptographic proof of source completeness. The local JSON request limit is 512 KiB; AI extraction accepts up to 30,000 characters. An unsupported rule must not be omitted just to publish a match.

The extraction tests cover explicit rules, unsupported alternatives, HTML source boundaries and draft isolation. The implementation does not automatically determine arbitrary natural-language eligibility or automatically publish raw jobs.

## What is included

- Responsive browser dashboard with search, category and status filters.
- Application lifecycle, history and deadline reminders shown in the dashboard.
- Analytics for current statuses and distinct opportunities that actually reached each stage.
- Transactional SQLite persistence and canonical URL deduplication.
- Command-line interface for automation and JSON output.
- Automatic, nondestructive migration of the original tracker database.

## Deadline-aware application planner (v1.2)

Open a saved opportunity to edit its estimated effort (5–480 minutes) and importance (1–10). Generate a plan using your daily time budget and a 1–14 day horizon. An exact dynamic-programming algorithm maximizes the sum of selected importance scores, subject to cumulative deadline capacity. It then places the selected work in earliest-deadline order, splitting tasks across days if needed. Overdue items are excluded, undated items use the horizon end, and ties favor less total work. This is a planning model, not an estimate of acceptance probability.

For example, with 60 minutes available, a 60-minute application worth 9 points loses to two 30-minute applications worth 6 points each. Tests compare the planner with exhaustive enumeration of 20 small seeded instances. The planner is limited to 250 saved opportunities and 6,720 minutes of horizon capacity.

Export all opportunities to CSV from the dashboard; spreadsheet formula-like text is escaped. Exports can contain personal information, so keep them private. Existing databases acquire effort and importance columns without erasing records (defaults: 30 minutes, 3 points).

## Start in under a minute

Python 3.11 or newer. No package installation, accounts, API keys or GPU required.

~~~bash
python dashboard.py
~~~

Open http://127.0.0.1:8765 for eligibility discovery. Open /tracker for saved application history, planning and manual records. All data stays in the local database.

### Command-line alternative

~~~bash
python opportunityhub.py add "Example organization" "SDE Internship" "https://example.com/jobs/1" --kind internship --deadline 2027-01-01
python opportunityhub.py list --kind internship --search SDE
python opportunityhub.py move 1 applied
python opportunityhub.py analytics
python opportunityhub.py history 1
~~~

Use --db PATH before the CLI subcommand or with dashboard.py to select a separate database. Back up your database before upgrading.

## Architecture

~~~mermaid
flowchart LR
  Browser[Browser dashboard] --> API[Loopback JSON API]
  CLI[Python CLI] --> Core[Tracker service]
  API --> Core
  Core --> DB[(SQLite)]
  DB --> History[Transition history]
~~~

The service normalizes HTTP(S) links while preserving query parameters that may identify different vacancies. A unique constraint and BEGIN IMMEDIATE protect duplicate inserts. Application state changes and audit entries commit together. The original database schema gains a type field with a safe "other" default, preserving existing records.

~~~mermaid
stateDiagram-v2
  [*] --> saved
  saved --> applied
  saved --> withdrawn
  applied --> interview
  applied --> offer
  applied --> rejected
  applied --> withdrawn
  interview --> offer
  interview --> rejected
  interview --> withdrawn
  offer --> accepted
  offer --> rejected
  offer --> withdrawn
~~~

## Tests and quality

~~~bash
python -m unittest discover -s tests -v
~~~

Tests cover concurrent duplicates, invalid URLs, state transitions, deadline order, analytics and browser API request protections. CI runs on Python 3.11, 3.12 and 3.13. The CI badge reflects actual workflow results.

## Security and limitations

The planner assumes all applications are ready to work on now, effort can be split, and every day has the same available time. Scores are user judgments rather than hiring predictions. Plans are suggestions, not automatic applications or reminders.

This is a single-user local prototype. The server binds only to 127.0.0.1, validates Host, requires a session-generated write token and checks the Origin header when present. The optional CLI employer-feed discovery performs public GET requests; profile data is never transmitted. No automated applications are performed. Other processes running on your machine may access the local service/database; this is not a multi-tenant authentication system. Deadline alerts are displayed in the dashboard, not sent in the background. Analytics count stages actually visited, so an offer without an interview does not increase the interview count. Greenhouse, Lever and Codeforces adapters are included; source review and freshness checks remain necessary. Never commit the local database or real personal records.
