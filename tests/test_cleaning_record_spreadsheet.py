import unittest
from datetime import datetime
from unittest.mock import patch

from aibnbclean.CleaningRecord import CleaningRecord, SPREADSHEET_COLUMNS
from aibnbclean.get_google_ss_header_dict import get_google_ss_header_dict


class TestCleaningRecordSpreadsheet(unittest.TestCase):
    def test_from_and_to_ssrow_use_only_requested_columns(self):
        headers = {name: index for index, name in enumerate(SPREADSHEET_COLUMNS)}
        row = [
            "reservation-id",
            "Listing",
            "airbnb",
            140,
            "yes",
            "12/30/2026",
            "12/31/2026",
            3,
            2,
        ]

        record = CleaningRecord.from_ssrow(2, row, headers)

        self.assertEqual(record.next_check_in_date, datetime(2026, 12, 31))
        self.assertEqual(record.next_guests_qty, 3)
        self.assertEqual(record.next_beds_qty, 2)
        expected_row = [
            "'reservation-id",
            "'Listing",
            "'airbnb",
            140,
            "'yes",
            "12/30/2026",
            "12/31/2026",
            3,
            2,
        ]
        self.assertEqual(record.to_ssrow(headers), expected_row)

    @patch("aibnbclean.get_google_ss_header_dict.build")
    def test_header_dict_rejects_missing_or_unexpected_columns(self, build):
        values = build.return_value.spreadsheets.return_value.values.return_value
        values.get.return_value.execute.return_value = {
            "values": [["id", "listing_name", "unexpected"]]
        }

        with self.assertRaisesRegex(ValueError, "Spreadsheet headers"):
            get_google_ss_header_dict(
                credentials=None, ss_id="spreadsheet", ss_name="Sheet1"
            )


if __name__ == "__main__":
    unittest.main()
