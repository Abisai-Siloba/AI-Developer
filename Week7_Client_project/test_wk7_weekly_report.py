import os
import smtplib
import unittest
from contextlib import redirect_stdout
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import call, patch

from Week7_Client_project.wk7_day3_testing_the_core import (
    ReportDeliveryError,
    generate_report,
    get_recipients,
    print_push_test,
    send_report,
)


class WeeklyReportTests(unittest.TestCase):
    def test_smtp_debug_redacts_outgoing_data(self):
        from Week7_Client_project.wk7_day3_testing_the_core import _DebugSMTP

        output = StringIO()
        client = _DebugSMTP.__new__(_DebugSMTP)

        with redirect_stderr(output):
            client._print_debug("send:", "AUTH PLAIN sensitive-token")

        self.assertIn("[outgoing SMTP data redacted]", output.getvalue())
        self.assertNotIn("sensitive-token", output.getvalue())

    def test_report_totals_and_top_accounts(self):
        sales = [
            {"client": "A", "amount": 300},
            {"client": "B", "amount": 500},
            {"client": "C", "amount": 400},
        ]

        report = generate_report(sales)

        self.assertIn("KES 1,200", report)
        self.assertIn("1. B - KES 500", report)
        self.assertIn("2. C - KES 400", report)
        self.assertIn("3. A - KES 300", report)

    def test_requires_exactly_three_managers(self):
        with patch.dict(
            os.environ,
            {"MANAGER_EMAILS": "one@example.com,two@example.com"},
            clear=True,
        ):
            with self.assertRaisesRegex(ReportDeliveryError, "exactly three"):
                get_recipients()

    def test_report_rejects_missing_or_invalid_sales_data(self):
        with self.assertRaises(ReportDeliveryError):
            generate_report([])
        with self.assertRaises(ReportDeliveryError):
            generate_report([{"client": "A", "amount": "invalid"}])

    @patch("Week7_Client_project.wk7_day3_testing_the_core.send_report")
    def test_print_push_test_prints_before_pushing(self, send_mock):
        output = StringIO()

        with redirect_stdout(output):
            print_push_test([{"client": "A", "amount": 100}])

        self.assertIn("PRINT TEST:", output.getvalue())
        self.assertIn("WEEKLY REPORT - Total: KES 100", output.getvalue())
        self.assertIn("PUSH TEST:", output.getvalue())
        send_mock.assert_called_once()

    @patch("Week7_Client_project.wk7_day3_testing_the_core._DebugSMTP_SSL")
    def test_sends_to_three_managers(self, smtp_ssl):
        with patch.dict(
            os.environ,
            {
                "GMAIL_ADDRESS": "sender@example.com",
                "GMAIL_APP_PASSWORD": "app password",
                "MANAGER_EMAILS": "one@example.com,two@example.com,three@example.com",
            },
            clear=True,
        ):
            send_report([{"client": "A", "amount": 100}])

        message = smtp_ssl.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertEqual(
            message["To"],
            "one@example.com, two@example.com, three@example.com",
        )
        smtp_ssl.return_value.__enter__.return_value.login.assert_called_once_with(
            "sender@example.com", "apppassword"
        )

    @patch("Week7_Client_project.wk7_day3_testing_the_core._DebugSMTP")
    @patch("Week7_Client_project.wk7_day3_testing_the_core._DebugSMTP_SSL")
    def test_falls_back_to_starttls_when_ssl_connection_closes(
        self, smtp_ssl, smtp
    ):
        smtp_ssl.side_effect = smtplib.SMTPServerDisconnected(
            "Connection unexpectedly closed"
        )
        with patch.dict(
            os.environ,
            {
                "GMAIL_ADDRESS": "sender@example.com",
                "GMAIL_APP_PASSWORD": "app-password",
                "MANAGER_EMAILS": "one@example.com,two@example.com,three@example.com",
            },
            clear=True,
        ):
            send_report([{"client": "A", "amount": 100}])

        smtp.assert_called_once_with("smtp.gmail.com", 587, timeout=30)
        server = smtp.return_value.__enter__.return_value
        server.starttls.assert_called_once()
        server.set_debuglevel.assert_called_once_with(1)
        server.login.assert_called_once_with("sender@example.com", "app-password")
        self.assertLess(
            server.method_calls.index(call.set_debuglevel(1)),
            server.method_calls.index(
                call.login("sender@example.com", "app-password")
            ),
        )
        server.send_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
