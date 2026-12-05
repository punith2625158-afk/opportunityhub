# OpportunityHub

A local-first opportunity and job application tracker with a transactional state machine, durable SQLite storage and an audit trail. It is a small working prototype, not a live job board or automated application service.

## Quick start

Python 3.11+; no third-party dependencies.

```bash
python opportunityhub.py add "Example Co" "SDE Intern" "https://example.com/jobs/1" --deadline 2027-01-01
python opportunityhub.py list
python opportunityhub.py move 1 applied
python opportunityhub.py history 1
python -m unittest discover -s tests -v
```

Use `--db PATH` before the subcommand to choose a different database.

## Engineering

- Canonical HTTP(S) URL deduplication: normalize hostname and default port, remove fragment, preserve query parameters.
- SQLite uniqueness constraint and immediate transactions prevent concurrent duplicate records.
- Explicit application lifecycle; repeated transitions are idempotent.
- Status updates and audit entries commit together.
- Deadline-ordered lists and JSON output.
- Six local regression tests include concurrent duplicate submissions.

```mermaid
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
```

The default database is ignored by Git. Use synthetic examples in public documentation; avoid committing personal application data. The system does not retrieve real job listings, follow URLs, send applications, or support multiple users. Deadline values are dates, not timezone-aware timestamps. It is an initial implementation based on the empty repository name, not a verified existing product specification.
