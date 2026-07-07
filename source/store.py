from __future__ import annotations

from pathlib import Path
from datetime import date, datetime, timezone
from typing import Optional

import pandas as pd

from source.gmail_client import ParsedEmail
from source.extractor import ExtractedEmail


DEFAULT_STORE_PATH = Path("data/emails.csv")


# The full set of columns the CSV should have, in display order.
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
    """
    Function to load the store from CSV, or return an empty DataFrame with the right columns
    if the file doesn't exist yet.
    In:
        - path: path to email store
    Out:
        - DataFrame with email information (one email per row) or empty df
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
    """
    Function to write the DataFrame to CSV.
    In:
        - df_updated: DataFrame with updates
        - path: path to email store
    """
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    df_updated.to_csv(tmp_path, index=False)
    tmp_path.replace(path)
    


def has_message(df: pd.DataFrame, message_id: str) -> bool:
    """Returns True if a row with this message_id already exists in the store. Used by the pipeline to skip extraction for already-processed emails.
    """
    if message_id in df['message_id'].values:
        return True
    else:
        return False


def upsert( df: pd.DataFrame, parsed: ParsedEmail, extracted: ExtractedEmail) -> pd.DataFrame:
    """
    Function to insert or update a row for an email.
    In:
        - df: DataFrame with emails
        - parsed: ParsedEmail object (fields extracted through Gmail API)
        - extracted: ExtractedEmail object (fields extracted using Anthropic API)
    Out: 
        - DataFrame with updated information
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
    """
    dict_records = df.to_dict(orient = 'records')
    return dict_records


if __name__ == "__main__":
    # test: load, print the shape, save back unchanged.
    # Should be a no-op on a real store, and creates an empty CSV on a fresh run.
    df = load()
    print(f"Loaded {len(df)} rows, columns: {list(df.columns)}")
    save(df)
    print("Saved.")