"""Persistence layer: pandas DataFrame as working memory, CSV as storage.

Design:
- One CSV: data/emails.csv. One row per Gmail message we've seen.
- Each row contains the raw fields (from ParsedEmail) plus the extracted
  fields (from ExtractedEmail). The application-level view is derived
  on the fly by the grouper, not stored.
- The store handles load, upsert, save. The pipeline calls these; the
  pipeline does NOT manipulate the DataFrame directly.
"""

from __future__ import annotations

from pathlib import Path
from datetime import date, datetime, timezone
from typing import Optional

import pandas as pd

from source.gmail_client import ParsedEmail
from source.extractor import ExtractedEmail


DEFAULT_STORE_PATH = Path("data/emails.csv")


# The full set of columns the CSV should have, in display order.
# Listing them explicitly (rather than inferring from whatever rows happen
# to exist) means an empty store still has the right shape, and missing
# fields in old rows get NaN rather than KeyError on read.
COLUMNS = [
    "message_id",
    "thread_id",
    "received_date",
    "subject",
    "sender",
    "body",
    # extracted fields
    "company",
    "recruiter",
    "role",
    "email_type",
    "event_date",
    "language",
    "confidence",
    "notes",
    "extracted_at",  # timestamp of when extraction was performed
]


def load(path: Path = DEFAULT_STORE_PATH) -> pd.DataFrame:
    """Load the store from CSV, or return an empty DataFrame with the right columns
    if the file doesn't exist yet.
    """

    col_types = {
        'message_id': str,
        'thread_id': str,
        'received_date': str,
        'subject': str,
        'sender': str,
        'body': str,
        'company': str,
        'recruiter': str,
        'role': str,
        'email_type': str,
        'event_date': str,
        'language': str,
        'confidence': str,
        'notes': str,
        'extracted_at': str
    }
    parse_dates =['received_date', 'event_date', 'extracted_at']

    #check if path exists
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    else:
        df = pd.read_csv(path, dtype=col_types, parse_dates=parse_dates)
        return df



def save(df_updated: pd.DataFrame, path: Path = DEFAULT_STORE_PATH) -> None:
    """Write the DataFrame to CSV atomically.
    
    Hints:
    - Atomic write: write to a temp path in the same directory, then rename.
      The rename is atomic on POSIX, so the real file is either the old or
      the new version, never half-written.
    - Use df.to_csv with index=False (we don't want pandas's row index in the file).
    - Make sure the parent directory exists (path.parent.mkdir(parents=True, exist_ok=True)).
    """
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    df_updated.to_csv(tmp_path, index=False)
    tmp_path.replace(path)
    


def has_message(df: pd.DataFrame, message_id: str) -> bool:
    """Return True if a row with this message_id already exists in the store.
    
    Used by the pipeline to skip extraction for already-processed emails.
    
    Hints:
    - Simplest: check if message_id is in df["message_id"].values
    - Edge case: empty DataFrame. Make sure this still works (it should
      naturally, but worth a sanity check).
    """
    if message_id in df['message_id'].values:
        return True
    else:
        return False


def upsert(
    df: pd.DataFrame,
    parsed: ParsedEmail,
    extracted: ExtractedEmail,
) -> pd.DataFrame:
    """Insert or update a row for this email.
    
    Returns the modified DataFrame. (Pandas operations sometimes return a new
    object rather than mutating in place, so the caller should always use the
    returned value rather than assuming the input was modified.)
    
    Hints:
    - Build a dict combining fields from parsed and extracted, plus extracted_at
      = datetime.utcnow().isoformat().
    - Two cases:
        a) message_id not in df → append the new row.
        b) message_id already in df → replace the existing row.
    - Appending: pd.concat([df, pd.DataFrame([new_row])], ignore_index=True).
    - Updating: df.loc[df["message_id"] == parsed.message_id, columns] = values.
      Or simpler: drop the existing row, then append.
    - Either way, make sure column order matches COLUMNS at the end.
    """
    #build new entry for the data frame
    extraction_time = datetime.now(tz=timezone.utc)
    email_row ={
        'message_id': parsed.message_id,
        'thread_id': parsed.thread_id,
        'received_date': parsed.received_date,
        'subject': parsed.subject,
        'sender': parsed.sender,
        'body': parsed.body,
        'company': extracted.company,
        'recruiter': extracted.recruiter,
        'role': extracted.role,
        'email_type': extracted.email_type,
        'event_date': extracted.event_date,
        'language': extracted.language,
        'confidence': extracted.confidence,
        'notes': extracted.notes,
        'extracted_at': extraction_time
    }

    #update dataframe
    if parsed.message_id not in df['message_id'].values:
        df_updated = pd.concat([df, pd.DataFrame([email_row])], ignore_index=True)
    else:
        df = df[df["message_id"] != parsed.message_id]
        df_updated = pd.concat([df, pd.DataFrame([email_row])], ignore_index=True)

    return df_updated




def to_records(df: pd.DataFrame) -> list[dict]:
    """Convert the DataFrame to a list of plain dicts.
    
    Useful for the grouper, which is easier to write against plain dicts
    than against pandas. Also handy for unit tests.
    
    Hints:
    - df.to_dict(orient="records") does exactly this.
    - Worth thinking about: dates will come out as pandas Timestamps, not
      datetime.date. Might want to convert. Or might not — depends on what
      the grouper actually needs. Leave a TODO comment for now.
    """
    dict_records = df.to_dict(orient = 'records')
    return dict_records


if __name__ == "__main__":
    # Smoke test: load, print the shape, save back unchanged.
    # Should be a no-op on a real store, and creates an empty CSV on a fresh run.
    df = load()
    print(f"Loaded {len(df)} rows, columns: {list(df.columns)}")
    save(df)
    print("Saved.")