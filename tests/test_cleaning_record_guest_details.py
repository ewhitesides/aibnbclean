import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

from aibnbclean.CleaningRecord import CleaningRecord


class TestCleaningRecordGuestDetails(unittest.TestCase):
    def _record(self):
        event = MagicMock()
        event.__getitem__.side_effect = {"UID": "reservation@example.com"}.__getitem__
        event.DTSTART = datetime(2026, 12, 30)
        event.DTEND = datetime(2026, 12, 31)

        record = CleaningRecord.from_gcal_home_cleaning(
            event, "Listing", "airbnb", 140, "yes"
        )
        record.reservation_url = "https://example.com/reservation"
        return record

    def _page_with_guest_details(self, details):
        page = MagicMock()
        page.url = "https://example.com/reservation"
        page.get_by_test_id.return_value.inner_text.return_value = details
        return page

    def test_counts_guest_summary_when_following_line_exists(self):
        record = self._record()
        page = self._page_with_guest_details(
            "Who's coming\nJane Doe\n+2\n2 adults"
        )

        record.set_guest_name_qty(page)

        self.assertEqual(record.guest_name, "Jane Doe")
        self.assertEqual(record.guests_qty, 3)

    def test_trailing_additional_guest_marker_does_not_index_past_content(self):
        record = self._record()
        page = self._page_with_guest_details("Who's coming\nJane Doe\n+2")

        with patch("builtins.print") as print_mock:
            record.set_guest_name_qty(page)

        self.assertEqual(record.guest_name, "Jane Doe")
        self.assertEqual(record.guests_qty, 1)
        print_mock.assert_called_once()
        self.assertIn("missing guest-count details", print_mock.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
