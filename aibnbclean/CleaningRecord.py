# ruff: noqa: N999

import hashlib
import os
import re
from datetime import date, datetime, timedelta
from unicodedata import normalize

from google import genai
from GoogleAiResponse import GoogleAiResponse
from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PWTimeoutError
from twilio.rest import Client

SPREADSHEET_COLUMNS = (
    "id",
    "listing_name",
    "listing_type",
    "cleaning_fee",
    "cleaning_date",
    "next_check_in_date",
    "next_check_in_guests_qty",
    "next_check_in_couch_bed_requested",
)


class GoogleAiResponseError(Exception):
    pass


class CleaningRecord:
    def __init__(
        self,
        id: str,
        spreadsheet_index: int | None,
        reservation_url: str | None,
        message_url: str | None,
        message_text: str | None,
        who_is_coming_text: str | None,
        listing_name: str,
        listing_type: str,
        cleaning_fee: int | None,
        check_in_date: datetime | None,
        check_out_date: datetime,
        guests_qty: int | None,
        couch_bed_requested: bool | None,
    ):
        self.id = id
        self.spreadsheet_index = spreadsheet_index
        self.reservation_url = reservation_url
        self.message_url = message_url
        self.message_text = message_text
        self.who_is_coming_text = who_is_coming_text
        self.listing_name = listing_name
        self.listing_type = listing_type
        self.cleaning_fee = cleaning_fee
        self.check_in_date = check_in_date
        self.check_out_date = check_out_date
        self.guests_qty = guests_qty
        self.couch_bed_requested = couch_bed_requested

    @classmethod
    def from_ssrow(cls, index, row, header_dict) -> "CleaningRecord":

        cleaning_date = row[header_dict["cleaning_date"]]
        if isinstance(cleaning_date, str):
            cleaning_date = datetime.strptime(
                row[header_dict["cleaning_date"]], "%m/%d/%Y"
            )
        elif isinstance(cleaning_date, date):
            cleaning_date = datetime.combine(cleaning_date, datetime.min.time())

        return cls(
            id=row[header_dict["id"]],
            spreadsheet_index=index,
            reservation_url=None,
            message_url=None,
            message_text=None,
            who_is_coming_text=None,
            listing_name=row[header_dict["listing_name"]],
            listing_type=row[header_dict["listing_type"]],
            cleaning_fee=None,
            check_in_date=None,
            check_out_date=cleaning_date,
            guests_qty=None,
            couch_bed_requested=None,
        )

    def to_ssrow(self, nextcr: "CleaningRecord | None", header_dict) -> list[object]:
        """
        Convert a CleaningRecord to spreadsheet cell values in header order.
        """
        values = {
            "id": self.id,
            "listing_name": self.listing_name,
            "listing_type": self.listing_type,
            "cleaning_fee": self.cleaning_fee,
            "cleaning_date": self.check_out_date,
            "next_check_in_date": nextcr.check_in_date if nextcr is not None else None,
            "next_check_in_guests_qty": nextcr.guests_qty
            if nextcr is not None
            else None,
            "next_check_in_couch_bed_requested": nextcr.couch_bed_requested
            if nextcr is not None
            else None,
        }

        output = []
        for header in sorted(header_dict, key=header_dict.get):
            value = values[header]
            if isinstance(value, date):
                output.append(value.strftime("%m/%d/%Y"))
            elif isinstance(value, str):
                # prefix single quote so we make sure spreadsheet interprets it as a string
                output.append(f"'{value}")
            else:
                output.append(value)

        return output

    @classmethod
    def from_gcal_ab_reservation(
        cls,
        gc_event,
        listing_name: str,
        listing_type: str,
    ) -> "CleaningRecord":

        split_desc = gc_event["DESCRIPTION"].split("\n")

        check_in_date = gc_event.DTSTART
        if isinstance(check_in_date, date):
            check_in_date = datetime.combine(check_in_date, datetime.min.time())

        check_out_date = gc_event.DTEND
        if isinstance(check_out_date, date):
            check_out_date = datetime.combine(check_out_date, datetime.min.time())

        return cls(
            id=split_desc[0].split("/")[-1].strip(),
            spreadsheet_index=None,
            reservation_url=split_desc[0].split("Reservation URL: ")[1].strip(),
            message_url=None,
            message_text=None,
            who_is_coming_text=None,
            listing_name=listing_name,
            listing_type=listing_type,
            cleaning_fee=None,
            check_in_date=check_in_date,
            check_out_date=check_out_date,
            guests_qty=None,
            couch_bed_requested=None,
        )

    @classmethod
    def from_gcal_home_cleaning(
        cls,
        gc_event,
        listing_name: str,
        listing_type: str,
    ) -> "CleaningRecord":

        # generate a 10 character code for the id so it's similar to
        # the airbnb reservation id
        id_p0 = gc_event["UID"].split("@")[0].strip()
        id_p1 = gc_event.DTSTART.strftime("%m/%d/%Y")
        id_p2 = gc_event.DTEND.strftime("%m/%d/%Y")
        id_str = id_p0 + id_p1 + id_p2

        check_in_date = gc_event.DTSTART
        if isinstance(check_in_date, date):
            check_in_date = datetime.combine(check_in_date, datetime.min.time())

        check_out_date = gc_event.DTEND
        if isinstance(check_out_date, date):
            check_out_date = datetime.combine(check_out_date, datetime.min.time())

        return cls(
            id=hashlib.md5(id_str.encode("utf-8")).hexdigest()[0:9].upper(),
            spreadsheet_index=None,
            reservation_url=None,
            message_url=None,
            message_text=None,
            who_is_coming_text=None,
            listing_name=listing_name,
            listing_type=listing_type,
            cleaning_fee=None,
            check_in_date=check_in_date,
            check_out_date=check_out_date,
            guests_qty=None,
            couch_bed_requested=None,
        )

    def set_message_url(self, page: Page):
        if self.reservation_url is None:
            raise ValueError("reservation_url is required")

        if page.url != self.reservation_url:
            page.goto(self.reservation_url)

        pattern = r"/hosting/p/inbox/folder/all/thread/\d+"
        match = re.search(pattern, page.content())
        if match:
            self.message_url = "https://www.airbnb.com" + match.group(0)

    def set_who_is_coming_text(self, page: Page):
        if self.reservation_url is None:
            raise ValueError("reservation_url is required")

        if page.url != self.reservation_url:
            page.goto(self.reservation_url)

        content = page.get_by_test_id("hosting-details-whos-coming").inner_text()

        self.who_is_coming_text = normalize("NFKD", content)

    def set_cleaning_fee(self, page: Page | None, default_cleaning_fee: int):
        try:
            if page is None:
                return

            if self.reservation_url is None:
                raise ValueError("reservation_url is required")

            if page.url != self.reservation_url:
                page.goto(self.reservation_url)

            page.get_by_test_id("hosting-details-payment-info").click()

            content = (
                page.get_by_label("You earn").get_by_text("Cleaning fee$").inner_text()
            )
            page.get_by_role("button", name="Close").click()

            # content example
            # 'Cleaning fee\n$140.00'

            content_lines = content.split("\n")
            cleaning_fee_str = content_lines[1].replace("$", "")
            self.cleaning_fee = int(float(cleaning_fee_str))

        except PWTimeoutError as e:
            print(f"set_cleaning_fee on {self.id}: {e}")

        finally:
            if self.cleaning_fee is None:
                self.cleaning_fee = default_cleaning_fee

    def set_message_text(self, page: Page):
        if self.message_url is None:
            raise ValueError("message_url is required")

        if page.url != self.message_url:
            page.goto(self.message_url)

        try:
            message_list = page.get_by_test_id("message-list")

            message_list.wait_for(state="visible", timeout=10000)

            # additional waiting for any additional rendering
            page.wait_for_timeout(3000)

            inner_text = message_list.inner_text()

            self.message_text = normalize("NFKD", inner_text)

        except PWTimeoutError as e:
            print(f"set_message_text on id {self.id}: {e}")

    def set_guests_qty_couch_bed_requested(
        self, api_key: str, guests: dict, beds: dict
    ):
        """
        example code
        https://ai.google.dev/gemini-api/docs/structured-output?lang=python
        """
        try:
            client = genai.Client(api_key=api_key)

            contents = f"""
                Read the MessageText and return the following

                guests_qty
                    return an int to indicate the number of guests

                    minimum/default is {guests["min"]} and
                    maximum is {guests["max"]}

                couch_bed_requested
                    return a boolean to indicate if the guest would like the
                    couch bed to be set up

                Message_Text
                {self.who_is_coming_text}
                {self.message_text}
            """

            response = client.models.generate_content(
                model=os.environ["AIBNBCLEAN_GEMINI_MODEL"],
                contents=contents,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": GoogleAiResponse,
                },
            )

            if type(response.parsed) is not GoogleAiResponse:
                raise GoogleAiResponseError("did not return GoogleAiResponse schema")

            google_ai_response: GoogleAiResponse = response.parsed

            self.guests_qty = google_ai_response.guests_qty
            self.couch_bed_requested = google_ai_response.couch_bed_requested

        except GoogleAiResponseError as e:
            raise GoogleAiResponseError(
                f"set_guests_qty_couch_bed_requested on id {self.id}: {e}"
            )

    def check_in_is_today(self) -> bool:
        # check_in_date should be datetime.datetime
        # today_datetime should be datetime.datetime
        today_datetime = datetime.combine(datetime.now().date(), datetime.min.time())

        return self.check_in_date is not None and self.check_in_date == today_datetime

    def cleaning_is_tomorrow(self) -> bool:
        # cleaning_date should be datetime.datetime
        # tomorrow_datetime should be datetime.datetime
        tomorrow_datetime = datetime.combine(
            (datetime.now() + timedelta(days=1)).date(), datetime.min.time()
        )

        return self.check_out_date == tomorrow_datetime

    def cleaning_is_within(self, days: int) -> bool:
        if not self.check_out_date:
            return False

        # make sure today has same timezone as self.cleaning_date for comparison
        if (
            hasattr(self.check_out_date, "tzinfo")
            and self.check_out_date.tzinfo is not None
        ):
            today = datetime.now(self.check_out_date.tzinfo)
        else:
            today = datetime.now()

        within = today + timedelta(days=days)

        return self.check_out_date >= today and self.check_out_date <= within

    def send_date_added_sms(
        self,
        tw_client: Client,
        tw_from_number: str,
        tw_to_number: str,
        spreadsheet_bitly_url: str,
    ):
        cleaning_date = self.check_out_date.strftime("%m/%d/%Y")

        text_body = f"""
Notification for {self.listing_name}
Cleaning Date added: {cleaning_date}
Cleaning Schedule: {spreadsheet_bitly_url}
"""
        tw_client.messages.create(to=tw_to_number, from_=tw_from_number, body=text_body)

    def send_date_removed_sms(
        self,
        tw_client: Client,
        tw_from_number: str,
        tw_to_number: str,
        spreadsheet_bitly_url: str,
    ):
        cleaning_date = self.check_out_date.strftime("%m/%d/%Y")
        text_body = f"""
Notification for {self.listing_name}
Cleaning Date removed: {cleaning_date}
Cleaning Schedule: {spreadsheet_bitly_url}
"""
        tw_client.messages.create(to=tw_to_number, from_=tw_from_number, body=text_body)

    def send_cleaning_reminder_sms(
        self,
        nextcr: "CleaningRecord | None",
        tw_client: Client,
        tw_from_number: str,
        tw_to_number: str,
        spreadsheet_bitly_url: str,
    ):

        cleaning_date = self.check_out_date.strftime("%m/%d/%Y")

        if self.listing_type == "airbnb":
            if nextcr is None:
                raise ValueError("nextcr is required for airbnb listings")

            # next_check_in_date
            if nextcr.check_in_date is not None:
                next_check_in_date = nextcr.check_in_date.strftime("%m/%d/%Y")
            else:
                next_check_in_date = "na"

            # guests_qty
            if nextcr.guests_qty:
                next_guests_qty = str(nextcr.guests_qty)
            else:
                next_guests_qty = "na"

            # couch_bed_requested
            if nextcr.couch_bed_requested is True:
                next_couch_bed_requested = "yes"
            else:
                next_couch_bed_requested = "no"

            # send twilio text sms with cleaning info
            text_body = f"""
Notification for {self.listing_name}
Cleaning Date: {cleaning_date}
Check In Date: {next_check_in_date}
Guests: {next_guests_qty}
Couch Bed Setup Requested: {next_couch_bed_requested}
Cleaning Schedule: {spreadsheet_bitly_url}
"""

            tw_client.messages.create(
                to=tw_to_number, from_=tw_from_number, body=text_body
            )

        elif self.listing_type == "home":
            text_body = f"""
Notification for {self.listing_name}
Cleaning Date: {cleaning_date}
Cleaning Schedule: {spreadsheet_bitly_url}
"""

            tw_client.messages.create(
                to=tw_to_number, from_=tw_from_number, body=text_body
            )

    def new_pay_reminder_task(self, td_api, td_project_id):
        if self.cleaning_fee:
            cleaning_fee = str(self.cleaning_fee)
        else:
            cleaning_fee = "na"

        td_api.add_task(
            project_id=td_project_id,
            content=f"pay cleaners {cleaning_fee} for {self.listing_name}",
            due_string="tomorrow 9am",
        )

    def new_check_airbnb_task(self, td_api, td_project_id):
        if self.listing_type != "airbnb":
            return

        td_api.add_task(
            project_id=td_project_id,
            content=f"check airbnb {self.listing_name}",
            due_string="tomorrow 9am",
        )
