from source import extractor
from source import gmail_client
from source import store
from pathlib import Path
import sys


def run(limit: int | None = None) -> None:
    """Fetch labelled emails, extract any new ones, persist to the store.

    Idempotent: re-running only extracts emails not already in the store.
    """
    df = store.load()
    n_before = len(df)
    new_count = 0
    skipped_count = 0

    for i, email in enumerate(gmail_client.fetch_labelled_emails()):
        if limit is not None and i >= limit:
            break

        if store.has_message(df, email.message_id):
            skipped_count += 1
            continue

        result = extractor.extract(
            email_subject=email.subject,
            email_from=email.sender,
            email_body=email.body,
            received_date=email.received_date,
        )
        df = store.upsert(df, email, result)
        new_count += 1

        # Progress line: shows what was just processed.
        print(
            f"[{new_count} new] {email.received_date} "
            f"{result.email_type:25s} {result.company or '—'}"
        )

    store.save(df)

    print()
    print(f"Before: {n_before} rows")
    print(f"Skipped (already in store): {skipped_count}")
    print(f"New extractions: {new_count}")
    print(f"After: {len(df)} rows")


if __name__ == "__main__":
    # Optional command-line arg: cap on number of emails to process.
    # Useful while iterating on the prompt; leave unset for full runs.
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    run(limit=limit)
        