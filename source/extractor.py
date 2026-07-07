"""Extract structured data from a single job-application email."""

from anthropic import Anthropic
from pydantic import BaseModel, Field
from typing import Literal, Optional
from datetime import date
from dotenv import load_dotenv
import json

load_dotenv()  # reads .env into environment variables

client = Anthropic()  # picks up ANTHROPIC_API_KEY from env

EmailType = Literal[
    "application_confirmation",
    "recruiter_outreach",
    "recruiter_reply",
    "screening_invite",
    "assessment_invite",
    "interview_invite",
    "interview_followup",
    "offer",
    "rejection",
    "withdrawal_by_me",
    "other",
]


class ExtractedEmail(BaseModel):
    company: Optional[str] = Field(
        description="Hiring company name, normalised (e.g. 'ING', not 'ING Bank N.V.'). None if unclear."
    )
    recruiter: Optional[str] = Field(
        description="Name of recruiting agency if the email is from one. Otherwise None."
    )
    role: Optional[str] = Field(
        description="Job title as stated in the email. None if not mentioned."
    )
    email_type: EmailType
    event_date: Optional[date] = Field(
        description="A date explicitly mentioned in the email body that refers to a future or past event (e.g. interview date, assessment deadline, application submission date). Return null if no such date is mentioned in the body. Do NOT use the email's received date as a fallback."
    )
    language: Literal["en", "nl", "other"]
    confidence: Literal["high", "medium", "low"] = Field(
        description="How confident the extraction is. 'low' flags the email for manual review."
    )
    notes: Optional[str] = Field(
        description="One short sentence for anything important that doesn't fit the schema. None if nothing notable."
    )


JSON_SCHEMA = json.dumps(ExtractedEmail.model_json_schema(), indent = 2)


SYSTEM_PROMPT = f"""You extract structured data from job-application emails for a personal tracker. The user has already filtered these emails as application-related; you do not need to decide relevance.

Return ONLY a JSON object matching the schema. No prose, no markdown fences:
{JSON_SCHEMA}

Rules:
- Normalise company names: strip legal suffixes (N.V., B.V., Ltd, GmbH), use the common short form.
- For `role`, copy the title as written. Do not invent or generalise.
- Emails may be in Dutch or English. Extract in the original language; do not translate the role title.
- `email_type` taxonomy:
  - application_confirmation: automated "we received your application"
  - recruiter_outreach: cold message from a recruiter about a role
  - recruiter_reply: recruiter responding to an application
  - screening_invite: request for a short phone/video screening call
  - assessment_invite: coding test, case study, personality test, etc.
  - interview_invite: formal interview scheduling (first round onwards)
  - interview_followup: post-interview message that is not yet a decision
  - offer: explicit offer of the role
  - rejection: explicit no
  - withdrawal_by_me: the user wrote to withdraw (outgoing email)
  - other: anything else (e.g. event invitations, GDPR notices, newsletters slipped through)
- Before classifying, identify whether the email contains a final decision about the application. A "final decision" means an explicit statement that:
  (a) the application has been declined/the user is not progressing → rejection
  (b) the user is being offered the role → offer
  (c) the user is being invited to a next stage (interview, assessment, screening) → the matching invite type
  If a final decision is present anywhere in the email body, that determines the classification, regardless of polite opening language. Application_confirmation is reserved for emails that ONLY confirm receipt of an application without communicating any further decision.
- If multiple types fit, pick the most advanced stage (offer > interview_invite > recruiter_reply > confirmation).
- Set `confidence` to 'low' if you had to guess the company or role, or if the email is ambiguous between types.
- event_date must be null unless a specific date appears in the email body referring to an event. The email's received date is not a fallback; the caller already has it separately.
- Do not hallucinate dates. If no date is stated in the body, return null for `relevant_date`."""


def extract(email_subject: str, email_from: str, email_body: str, received_date: date) -> ExtractedEmail:

    """
    Function to extract structured data from a single email.
    In:
        - email_subject: ParsedEmail.subject
        - email_from: ParsedEmail.from
        - email_body: ParsedEmail.body
        - received_date: ParsedEmail.received_date
    Out:
        - ExtractedEmail object
    """
    user_content = f"""Subject: {email_subject}
                    From: {email_from}
                    Received: {received_date.isoformat()}

                    ---
                    {email_body}
                    """

    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=500,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].removeprefix("json").strip()

    return ExtractedEmail(**json.loads(raw))




if __name__ == "__main__":
    # Quick test —> run `python -m src.extractor` from project root
    sample = extract(
        email_subject="Bevestiging van je sollicitatie — Data Scientist",
        email_from="careers@asr.nl",
        email_body=(
            "Beste Elvira,\n\n"
            "Bedankt voor je sollicitatie voor de functie Data Scientist "
            "binnen het Young Professional Programme bij a.s.r. "
            "We hebben je CV in goede orde ontvangen op 15 april 2026 "
            "en nemen binnen twee weken contact met je op.\n\n"
            "Met vriendelijke groet,\n"
            "Recruitment a.s.r."
        ),
        received_date=date(2026, 4, 15),
    )
    print(sample.model_dump_json(indent=2))