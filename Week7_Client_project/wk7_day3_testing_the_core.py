"""Generate and email the weekly sales report every Monday at 8:00 AM."""

import argparse
import os
import smtplib
import sys
import time
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv


SCRIPT_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = SCRIPT_DIR.parent
load_dotenv(REPOSITORY_ROOT / ".env")


class ReportDeliveryError(Exception):
    """A plain-language error that can be shown to the operator."""


class _RedactedSMTPDebug:
    """Keep SMTP debug replies while preventing outgoing secrets from printing."""

    def _print_debug(self, *args) -> None:
        if args and args[0] == "send:":
            print("send: [outgoing SMTP data redacted]", file=sys.stderr)
            return
        super()._print_debug(*args)


class _DebugSMTP(_RedactedSMTPDebug, smtplib.SMTP):
    pass


class _DebugSMTP_SSL(_RedactedSMTPDebug, smtplib.SMTP_SSL):
    pass


SAMPLE_SALES = [
    {"client": "Kamau Stores", "amount": 32000},
    {"client": "Otieno Wholesale", "amount": 38000},
    {"client": "Hassan Traders", "amount": 21000},
    {"client": "Karaniya Tradings", "amount": 36000},
    {"client": "Kasturi Mat", "amount": 56000},
    {"client": "Lions Bargains", "amount": 38000},
    {"client": "Salpro Kenya", "amount": 50000},
    {"client": "Calix ltd", "amount": 40000},
]


def generate_report(sales_data: list[dict]) -> str:
    """Turn raw sales rows into a formatted text report."""
    if not isinstance(sales_data, list) or not sales_data:
        raise ReportDeliveryError("No sales data is available for the weekly report.")

    try:
        for row in sales_data:
            if not isinstance(row, dict):
                raise ValueError
            client = str(row["client"]).strip()
            amount = row["amount"]
            if not client:
                raise ValueError
            if not isinstance(amount, (int, float)) or isinstance(amount, bool):
                raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise ReportDeliveryError(
            "Sales data must contain a client name and a numeric amount."
        ) from exc

    total = sum(row["amount"] for row in sales_data)
    top_3 = sorted(sales_data, key=lambda row: row["amount"], reverse=True)[:3]

    lines = [f"WEEKLY REPORT - Total: KES {total:,}", ""]
    lines.append("TOP 3 ACCOUNTS:")
    for index, row in enumerate(top_3, 1):
        lines.append(f"  {index}. {row['client']} - KES {row['amount']:,}")
    return "\n".join(lines)


def build_email(report: str, recipients: list[str]) -> EmailMessage:
    """Build a plain-text email containing the weekly report."""
    message = EmailMessage()
    message["To"] = ", ".join(recipients)
    message["Subject"] = "Weekly Sales Report"
    message.set_content(report)
    return message


def get_recipients() -> list[str]:
    """Read and validate three manager addresses from MANAGER_EMAILS."""
    value = os.getenv("MANAGER_EMAILS", "")
    recipients = [address.strip() for address in value.split(",") if address.strip()]
    if len(recipients) != 3:
        raise ReportDeliveryError(
            "MANAGER_EMAILS must contain exactly three comma-separated addresses"
        )
    for address in recipients:
        if "@" not in address or "." not in address.rsplit("@", 1)[-1]:
            raise ReportDeliveryError(
                f"Invalid manager email address: {address}"
            )
    return recipients


def send_report(sales_data: list[dict] | None = None) -> None:
    """Send the weekly report to the configured managers."""
    gmail_address = os.getenv("GMAIL_ADDRESS", "").strip().strip('"').strip("'")
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "").strip().strip('"').strip("'")
    missing = [
        name
        for name, value in (
            ("GMAIL_ADDRESS", gmail_address),
            ("GMAIL_APP_PASSWORD", app_password),
            ("MANAGER_EMAILS", os.getenv("MANAGER_EMAILS", "").strip()),
        )
        if not value
    ]
    if missing:
        raise ReportDeliveryError(
            "Missing required environment setting(s): " + ", ".join(missing)
        )

    recipients = get_recipients()
    report = generate_report(SAMPLE_SALES if sales_data is None else sales_data)
    message = build_email(report, recipients)
    message["From"] = gmail_address

    last_connection_error = None
    for port in (465, 587):
        stage = "connect"
        try:
            if port == 465:
                server_context = _DebugSMTP_SSL(
                    "smtp.gmail.com", 465, timeout=30
                )
            else:
                server_context = _DebugSMTP("smtp.gmail.com", 587, timeout=30)

            with server_context as server:
                if port == 587:
                    stage = "TLS setup"
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                stage = "authentication"
                print(
                    f"SMTP debug enabled on port {port}; outgoing commands are "
                    "redacted.",
                    file=sys.stderr,
                )
                server.set_debuglevel(1)
                server.login(gmail_address, app_password)
                stage = "message delivery"
                server.send_message(message)
            break
        except smtplib.SMTPAuthenticationError as exc:
            raise ReportDeliveryError(
                "Gmail rejected the sender address or App Password. "
                "Use the Gmail account's App Password."
            ) from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise ReportDeliveryError(
                f"Gmail refused one or more recipients: {exc.recipients}"
            ) from exc
        except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected,
                TimeoutError, OSError) as exc:
            if stage != "connect":
                raise ReportDeliveryError(
                    f"Gmail connection closed during {stage}; the send was not "
                    "retried because delivery may already have occurred."
                ) from exc
            last_connection_error = exc
        except smtplib.SMTPException as exc:
            raise ReportDeliveryError(
                f"Gmail SMTP error during {stage}: {exc}"
            ) from exc
    else:
        raise ReportDeliveryError(
            "Could not establish a connection to Gmail on ports 465 or 587. "
            "Check your internet/firewall settings and try again. "
            f"Last connection error: {last_connection_error}"
        ) from last_connection_error

    print(f"Weekly report sent to {len(recipients)} managers.")


def print_push_test(sales_data: list[dict] | None = None) -> None:
    """Print the report and send it as a live delivery test."""
    sales = SAMPLE_SALES if sales_data is None else sales_data
    report = generate_report(sales)
    print("PRINT TEST:")
    print(report)
    print("\nPUSH TEST:")
    send_report(sales)


def run_scheduler(report_time: str = "08:00") -> None:
    """Run the report job every Monday at the configured time."""
    try:
        import schedule
    except ImportError as exc:
        raise RuntimeError(
            "Install the schedule package with 'python -m pip install schedule'"
        ) from exc

    def scheduled_job() -> None:
        try:
            send_report()
        except ReportDeliveryError as exc:
            print(f"Weekly report failed: {exc}", file=sys.stderr)
        except Exception as exc:
            print(f"Unexpected weekly report failure: {exc}", file=sys.stderr)

    if report_time.count(":") != 1:
        raise ReportDeliveryError(
            "Scheduler time must use 24-hour HH:MM format."
        )
    hour_text, minute_text = report_time.split(":")
    if (
        not hour_text.isdigit()
        or not minute_text.isdigit()
        or not (0 <= int(hour_text) <= 23)
        or not (0 <= int(minute_text) <= 59)
    ):
        raise ReportDeliveryError(
            "Scheduler time must use 24-hour HH:MM format."
        )
    schedule.every().monday.at(report_time).do(scheduled_job)
    print(f"Weekly report scheduler started for every Monday at {report_time}.")
    while True:
        schedule.run_pending()
        time.sleep(60)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send or schedule the weekly sales report."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--send-now",
        action="store_true",
        help="send the sample weekly report immediately",
    )
    mode.add_argument(
        "--test",
        "--test-print-push",
        dest="test_print_push",
        action="store_true",
        help="print the sample report and send it to all three managers",
    )
    mode.add_argument(
        "--schedule",
        action="store_true",
        help="send every Monday at 08:00",
    )
    parser.add_argument(
        "--time",
        default="08:00",
        help="Monday send time in 24-hour format (default: 08:00)",
    )
    args = parser.parse_args()

    try:
        if args.schedule:
            run_scheduler(args.time)
        elif args.test_print_push:
            print_push_test()
        else:
            send_report()
    except ReportDeliveryError as exc:
        parser.exit(1, f"Error: {exc}\n")
    except RuntimeError as exc:
        parser.exit(1, f"Setup error: {exc}\n")
    except KeyboardInterrupt:
        parser.exit(130, "\nStopped by operator.\n")


if __name__ == "__main__":
    main()
