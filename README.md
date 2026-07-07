# Email Job Tracker

A personal tool that reads job-application emails from Gmail and produces a structured tracker of applications, responses, and outcomes.

## How it works

1. Fetches emails labelled `work` from Gmail (label applied manually by the user).
2. Extracts structured data from each email using the Anthropic API: company, role, email type, relevant date.
3. Groups emails into applications by company and role.
4. Stores everything in a local csv file.
5. Flags applications with no response after a configurable threshold (TODO).

## Status

Work in progress. 
Step 5 not currently implemented.
Inconsistencies remain in the grouper logic to correctly group all emails pertaining to the same application and for handling None values in the company and/or role fields.

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# then fill in .env with real values
```

Gmail access requires OAuth credentials from Google Cloud Console (see `docs/gmail_setup.md`).

## Project structure
src/
├── extractor.py      # LLM-based extraction of structured data from an email
├── gmail_client.py   # Gmail API wrapper, incremental fetch by historyId
├── grouper.py        # Collapse per-email extractions into application records
├── store.py          # SQLite persistence
└── main.py           # Orchestration

## Usage

TODO — once main.py exists.

## Notes

- The `work` label in Gmail is the source of truth for relevance. Emails without it are ignored.
- Extractions with `confidence: low` are flagged for manual review.
- No data leaves the local machine except email contents sent to the Anthropic API for extraction.