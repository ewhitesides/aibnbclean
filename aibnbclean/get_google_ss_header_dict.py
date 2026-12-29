from google.oauth2 import service_account
from googleapiclient.discovery import build

SPREADSHEET_COLUMNS = (
    "id",
    "listing_name",
    "listing_type",
    "cleaning_fee",
    "laundry",
    "cleaning_date",
    "next_check_in_date",
    "next_check_in_guests_qty",
    "next_check_in_couch_bed_requested",
)


def get_google_ss_header_dict(
    credentials: service_account.Credentials, ss_id: str, ss_name: str
):

    service = build("sheets", "v4", credentials=credentials)
    sheet = service.spreadsheets()

    result = sheet.values().get(spreadsheetId=ss_id, range=f"{ss_name}!A1:Z1").execute()

    values = result.get("values", [])

    headers = values[0] if values else []
    missing_headers = set(SPREADSHEET_COLUMNS) - set(headers)
    unexpected_headers = set(headers) - set(SPREADSHEET_COLUMNS)
    if missing_headers or unexpected_headers or len(headers) != len(set(headers)):
        raise ValueError(
            "Spreadsheet headers must contain exactly "
            f"{', '.join(SPREADSHEET_COLUMNS)}; "
            f"missing={sorted(missing_headers)}, "
            f"unexpected={sorted(unexpected_headers)}"
        )

    return {header: i for i, header in enumerate(headers)}
