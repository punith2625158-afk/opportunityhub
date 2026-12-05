# OpportunityHub

![CI](https://github.com/punith2625158-afk/opportunityhub/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![Dependencies](https://img.shields.io/badge/runtime_dependencies-0-16803c)

A local-first student opportunity workspace for organizing internships, jobs, scholarships, competitions and training programs. Track deadlines, maintain application history and understand your progress without uploading personal records to a third-party service.

## What is included

- Responsive browser dashboard with search, category and status filters.
- Application lifecycle, history and deadline reminders shown in the dashboard.
- Analytics for current statuses and distinct opportunities that actually reached each stage.
- Transactional SQLite persistence and canonical URL deduplication.
- Command-line interface for automation and JSON output.
- Automatic, nondestructive migration of the original tracker database.

## Start in under a minute

Python 3.11 or newer. No package installation, accounts, API keys or GPU required.

~~~bash
python dashboard.py
~~~

Open http://127.0.0.1:8765. Add opportunities manually using their original source links. All data stays in the local database.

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

This is a single-user local prototype. The server binds only to 127.0.0.1, validates Host, requires a session-generated write token and checks the Origin header when present. No external requests or automated applications are performed. Other processes running on your machine may access the local service/database; this is not a multi-tenant authentication system. Deadline alerts are displayed in the dashboard, not sent in the background. Analytics count stages actually visited, so an offer without an interview does not increase the interview count. No live opportunity feed is included yet. Never commit the local database or real personal records.
