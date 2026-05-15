from source import extractor
from source import gmail_client

def pipeline_test():
    for i, email in enumerate(gmail_client.fetch_labelled_emails()):
        if i >=10:
            break
        result = extractor.extract(
            email_subject=email.subject, 
            email_from=email.sender, 
            email_body=email.body, 
            received_date= email.received_date
        )
        print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    pipeline_test()
        