import csv
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import call, patch

import wk5_day5_project_automation_tool as reminders


class ContactFileTests(unittest.TestCase):
    def write_contacts(self, rows, header=("name", "phone")):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = Path(temp_dir.name) / "contacts.csv"
        with path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def test_reads_named_international_contacts(self):
        path = self.write_contacts(
            [("Amina", "+254712345678"), ("Brian", "+254722345678")]
        )

        self.assertEqual(
            reminders.load_contacts(path),
            [
                {"name": "Amina", "phone": "+254712345678"},
                {"name": "Brian", "phone": "+254722345678"},
            ],
        )

    def test_rejects_missing_columns_and_invalid_numbers(self):
        missing_phone = self.write_contacts([("Amina",)], header=("name",))
        invalid_phone = self.write_contacts([("Amina", "0712345678")])

        with self.assertRaisesRegex(ValueError, "missing required column"):
            reminders.load_contacts(missing_phone)
        with self.assertRaisesRegex(ValueError, "international format"):
            reminders.load_contacts(invalid_phone)

    def test_rejects_duplicate_numbers(self):
        path = self.write_contacts(
            [("Amina", "+254712345678"), ("Brian", "+254712345678")]
        )

        with self.assertRaisesRegex(ValueError, "duplicate phone number"):
            reminders.load_contacts(path)


class MessageFileTests(unittest.TestCase):
    def write_messages(self, content):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = Path(temp_dir.name) / "messages.json"
        path.write_text(json.dumps(content), encoding="utf-8")
        return path

    def test_loads_both_message_bodies_from_json(self):
        path = self.write_messages(
            {
                "meeting": "Dear {name}, weekly reminder",
                "contribution": "Dear {name}, monthly reminder",
            }
        )

        self.assertEqual(
            reminders.load_messages(path),
            {
                "meeting": "Dear {name}, weekly reminder",
                "contribution": "Dear {name}, monthly reminder",
            },
        )

    def test_rejects_missing_or_empty_message(self):
        missing = self.write_messages({"meeting": "Weekly reminder"})
        empty = self.write_messages(
            {"meeting": "Dear {name}, weekly reminder", "contribution": " "}
        )
        missing_name = self.write_messages(
            {"meeting": "Weekly reminder", "contribution": "Monthly reminder"}
        )

        with self.assertRaisesRegex(ValueError, "missing message"):
            reminders.load_messages(missing)
        with self.assertRaisesRegex(ValueError, "non-empty string"):
            reminders.load_messages(empty)
        with self.assertRaisesRegex(ValueError, "placeholder"):
            reminders.load_messages(missing_name)

    def test_default_file_contains_both_reminder_texts(self):
        self.assertEqual(
            reminders.load_messages(),
            {
                "meeting": (
                    "Dear {name}, Will be having our weekly meeting tomorrow "
                    "saturday at 8:00pm, kindly keep time"
                ),
                "contribution": (
                    "Dear {name}, Kindly remember to pay your monthly contribution "
                    "to keep your membership active"
                ),
            },
        )


class SendingTests(unittest.TestCase):
    def setUp(self):
        self.contacts = [
            {"name": "Amina", "phone": "+254712345678"},
            {"name": "Brian", "phone": "+254722345678"},
        ]

    def test_no_arguments_prints_help_without_sending(self):
        output = StringIO()
        with redirect_stdout(output):
            reminders.main([])

        self.assertIn("usage:", output.getvalue())

    def test_logs_reason_when_reminder_fails(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        log_path = Path(temp_dir.name) / "sms_run.log"
        error_output = StringIO()

        with patch.object(reminders, "SMS_LOG_FILE", log_path):
            with patch.object(
                reminders,
                "load_contacts",
                side_effect=FileNotFoundError("contacts file missing"),
            ):
                with redirect_stderr(error_output):
                    with self.assertRaises(SystemExit) as raised:
                        reminders.main(["--meeting"])

        self.assertEqual(raised.exception.code, 1)
        log_content = log_path.read_text(encoding="utf-8")
        self.assertIn("contacts file missing", log_content)
        self.assertIn("SMS NOT SENT", log_content)
        self.assertIn("contacts file missing", error_output.getvalue())

    @patch.object(reminders, "load_credentials", return_value=("sandbox", "key", None))
    @patch.object(reminders, "load_contacts")
    @patch.object(reminders.africastalking, "initialize")
    @patch.object(reminders.africastalking, "SMS")
    def test_sends_selected_message_to_all_members(
        self, sms_service, _initialize, load_contacts, _credentials
    ):
        load_contacts.return_value = self.contacts
        sms_service.send.side_effect = [
            {"SMSMessageData": {"Recipients": [{"status": "Success"}]}},
            {"SMSMessageData": {"Recipients": [{"status": "Success"}]}},
        ]

        reminders.send_reminder("Dear {name}, weekly meeting message")

        self.assertEqual(
            sms_service.send.call_args_list,
            [
                call(
                    "Dear Amina, weekly meeting message",
                    ["+254712345678"],
                    sender_id=None,
                ),
                call(
                    "Dear Brian, weekly meeting message",
                    ["+254722345678"],
                    sender_id=None,
                ),
            ],
        )

    @patch.object(reminders, "load_credentials", return_value=("sandbox", "key", None))
    @patch.object(reminders, "load_contacts")
    @patch.object(reminders.africastalking, "initialize")
    @patch.object(reminders.africastalking, "SMS")
    def test_parses_json_text_provider_response(
        self, sms_service, _initialize, load_contacts, _credentials
    ):
        load_contacts.return_value = self.contacts
        sms_service.send.side_effect = [
            json.dumps(
                {"SMSMessageData": {"Recipients": [{"status": "Success"}]}}
            ),
            json.dumps(
                {"SMSMessageData": {"Recipients": [{"status": "Success"}]}}
            ),
        ]

        reminders.send_reminder("Dear {name}, weekly meeting message")

        self.assertEqual(sms_service.send.call_count, 2)

    @patch.object(reminders, "load_credentials", return_value=("sandbox", "key", None))
    @patch.object(reminders, "load_contacts")
    @patch.object(reminders.africastalking, "initialize")
    @patch.object(reminders.africastalking, "SMS")
    def test_reports_provider_message_when_result_count_mismatches(
        self, sms_service, _initialize, load_contacts, _credentials
    ):
        load_contacts.return_value = self.contacts[:1]
        sms_service.send.return_value = {
            "SMSMessageData": {
                "Message": "Sender ID rejected",
                "Recipients": [],
            }
        }

        with self.assertRaisesRegex(
            reminders.SMSDeliveryError,
            "Amina: provider returned 0 recipient result\\(s\\) for 1 recipient\\."
            " Provider message: Sender ID rejected",
        ):
            reminders.send_reminder("Dear {name}, weekly meeting message")

    @patch.object(reminders, "load_credentials", return_value=("sandbox", "key", None))
    @patch.object(reminders, "load_contacts")
    @patch.object(reminders.africastalking, "initialize")
    @patch.object(reminders.africastalking, "SMS")
    def test_reports_recipient_rejection(
        self, sms_service, _initialize, load_contacts, _credentials
    ):
        load_contacts.return_value = self.contacts
        sms_service.send.side_effect = [
            {"SMSMessageData": {"Recipients": [{"status": "Success"}]}},
            {
                "SMSMessageData": {
                    "Recipients": [
                        {
                            "status": "Invalid Number",
                            "statusCode": 400,
                            "message": "Number rejected",
                        }
                    ]
                }
            },
        ]

        with self.assertRaisesRegex(
            reminders.SMSDeliveryError,
            "Brian: provider did not accept SMS: "
            "Invalid Number \\(provider code 400\\): Number rejected",
        ):
            reminders.send_reminder("Dear {name}, monthly contribution message")

    @patch.object(
        reminders, "load_credentials", return_value=("sandbox", "key", "invalid-id")
    )
    @patch.object(reminders, "load_contacts")
    @patch.object(reminders.africastalking, "initialize")
    @patch.object(reminders.africastalking, "SMS")
    def test_retries_without_sender_id_after_provider_rejection(
        self, sms_service, _initialize, load_contacts, _credentials
    ):
        load_contacts.return_value = self.contacts
        sms_service.send.side_effect = [
            {
                "SMSMessageData": {
                    "Message": "Sender ID is not registered",
                    "Recipients": [],
                }
            },
            {"SMSMessageData": {"Recipients": [{"status": "Success"}]}},
            {
                "SMSMessageData": {
                    "Recipients": [{"status": "Success"}]
                }
            },
        ]

        reminders.send_reminder("Dear {name}, weekly meeting message")

        self.assertEqual(sms_service.send.call_count, 3)
        self.assertEqual(
            sms_service.send.call_args_list[0][1]["sender_id"], "invalid-id"
        )
        self.assertIsNone(sms_service.send.call_args_list[1][1]["sender_id"])
        self.assertEqual(
            sms_service.send.call_args_list[2][0][0],
            "Dear Brian, weekly meeting message",
        )
        self.assertEqual(
            sms_service.send.call_args_list[2][1]["sender_id"], None
        )

    @patch.object(
        reminders, "load_credentials", return_value=("sandbox", "key", "invalid-id")
    )
    @patch.object(reminders, "load_contacts")
    @patch.object(reminders.africastalking, "initialize")
    @patch.object(reminders.africastalking, "SMS")
    def test_retries_without_sender_id_after_provider_request_error(
        self, sms_service, _initialize, load_contacts, _credentials
    ):
        load_contacts.return_value = self.contacts
        sms_service.send.side_effect = [
            reminders.AfricasTalkingException("Invalid sender ID"),
            {"SMSMessageData": {"Recipients": [{"status": "Success"}]}},
            {
                "SMSMessageData": {
                    "Recipients": [{"status": "Success"}]
                }
            },
        ]

        reminders.send_reminder("Dear {name}, weekly meeting message")

        self.assertEqual(sms_service.send.call_count, 3)
        self.assertIsNone(sms_service.send.call_args_list[1][1]["sender_id"])

    @patch.object(
        reminders, "load_credentials", return_value=("sandbox", "key", "invalid-id")
    )
    @patch.object(reminders, "load_contacts")
    @patch.object(reminders.africastalking, "initialize")
    @patch.object(reminders.africastalking, "SMS")
    def test_does_not_retry_sender_id_after_partial_acceptance(
        self, sms_service, _initialize, load_contacts, _credentials
    ):
        load_contacts.return_value = self.contacts[:1]
        sms_service.send.return_value = {
            "SMSMessageData": {
                "Message": "Sender ID invalid",
                "Recipients": [{"status": "Success"}],
            }
        }

        reminders.send_reminder("Dear {name}, weekly meeting message")

        sms_service.send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
