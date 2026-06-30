import pandas as pd
from pathlib import Path
from source import store


def derive_applications(df: pd.DataFrame) -> pd.DataFrame:
    """Group per-email rows into application-level records."""

    records = []

    # Case 1: rows with a real company → group by (company, role)
    with_company = df[df['company'].notna()]
    for (company, role), group in with_company.groupby(['company', 'role']):
        records.append(_make_application_record(group, company, role))

    # Case 2: rows without a company → each row is its own application
    without_company = df[df['company'].isna()]
    for _, row in without_company.iterrows():
        group = pd.DataFrame([row])
        records.append(_make_application_record(group, None, row['role']))

    return pd.DataFrame(records)


def _make_application_record(group: pd.DataFrame, company, role) -> dict:
    """Summarise a group of emails (all for one application) into one record."""
    group = group.sort_values('received_date')
    first = group.iloc[0]
    last = group.iloc[-1]
    return {
        'application_date': first['received_date'],
        'company': company,
        'role': role,
        'recruiter': first['recruiter'],
        'status': last['email_type'],
        'last_contact_date': last['received_date'],
        'email_count': len(group),
        'message_ids': list(group['message_id']),
        'event_dates': [d for d in group['event_date'] if pd.notna(d)],
    }


if __name__ == "__main__":
    df = store.load()
    applications = derive_applications(df)
    print(applications.to_string())