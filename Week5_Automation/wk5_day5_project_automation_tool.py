''' SMS AUTOMATION '''

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import africastalking
from africastalking.Service import AfricasTalkingException
import requests
from dotenv import load_dotenv


PROJECT_DIR = Path(__file__).resolve().parent.parent
SCRIPT_DIR = Path(__file__).resolve().parent
CONTACTS_FILE = SCRIPT_DIR / "contacts.csv"
ENV_FILE = PROJECT_DIR / ".env"
MESSAGES_FILE = SCRIPT_DIR / "sms_messages.json"
SMS_LOG_FILE = SCRIPT_DIR / "sms_run.log"
PHONE_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


class SMSDeliveryError(Exception):
    """An Africa's Talking SMS delivery error."""


def log_sms_failure(reason):
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    with SMS_LOG_FILE.open("a", encoding="utf-8") as log_file:
        log_file.write(f"{timestamp} | SMS NOT SENT | {reason}\n")


def is_sender_id_rejection(detail):
    if not isinstance(detail, str):
        return False
    normalized = " ".join(re.sub(r"[^a-z0-9]+", " ", detail.casefold()).split())
    mentions_sender_id = (
        "sender id" in normalized
        or "senderid" in normalized
        or "sender name" in normalized
    )
    rejection_terms = (
        "invalid",
        "rejected",
        "not registered",
        "unregistered",
        "unauthorized",
        "not authorized",
        "not allowed",
        "not found",
        "not associated",
        "not configured",
    )
    return mentions_sender_id and any(term in normalized for term in rejection_terms)


def provider_sender_id_rejection(response, expected_count):
    if not isinstance(response, dict):
        return None

    sms_data = response.get("SMSMessageData")
    recipients = sms_data.get("Recipients") if isinstance(sms_data, dict) else None
    if isinstance(recipients, list) and any(
        isinstance(result, dict)
        and isinstance(result.get("status"), str)
        and result["status"].casefold() == "success"
        for result in recipients
    ):
        return None

    for payload in (response, sms_data):
        if not isinstance(payload, dict):
            continue
        for key in ("error", "errorMessage", "message", "Message"):
            detail = payload.get(key)
            if is_sender_id_rejection(detail):
                return detail

    if isinstance(recipients, list) and len(recipients) == expected_count:
        details = []
        for result in recipients:
            if not isinstance(result, dict):
                return None
            detail = " ".join(
                value
                for value in (result.get("status"), result.get("message"))
                if isinstance(value, str) and value
            )
            if not is_sender_id_rejection(detail):
                return None
            details.append(detail)
        return "; ".join(details)
    return None


def decode_provider_response(response):
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except json.JSONDecodeError as exc:
            raise SMSDeliveryError(
                f"provider returned invalid JSON text: {exc.msg} at character {exc.pos}."
            ) from exc
    if not isinstance(response, dict):
        raise SMSDeliveryError(
            f"provider returned {type(response).__name__}; expected a JSON object."
        )
    return response


def send_without_sender_id(message, recipients, rejection_reason):
    print(
        f"Provider rejected SMS_SENDER_ID ({rejection_reason}); "
        "retrying without it.",
        file=sys.stderr,
    )
    try:
        return africastalking.SMS.send(message, recipients, sender_id=None)
    except (AfricasTalkingException, requests.RequestException) as exc:
        raise SMSDeliveryError(
            "provider request failed after retrying without SMS_SENDER_ID "
            f"({rejection_reason}): {exc}"
        ) from exc


def load_messages(path=MESSAGES_FILE):
    with path.open("r", encoding="utf-8") as messages_file:
        messages = json.load(messages_file)

    required_messages = {"meeting", "contribution"}
    if not isinstance(messages, dict):
        raise ValueError(f"{path} must contain a JSON object.")

    missing_messages = required_messages.difference(messages)
    if missing_messages:
        raise ValueError(
            f"{path} is missing message(s): {', '.join(sorted(missing_messages))}."
        )

    cleaned_messages = {}
    for key in required_messages:
        message = messages[key]
        if not isinstance(message, str) or not message.strip():
            raise ValueError(f"{path}: '{key}' message must be a non-empty string.")
        if "{name}" not in message:
            raise ValueError(
                f"{path}: '{key}' message must include the '{{name}}' placeholder."
            )
        cleaned_messages[key] = message.strip()
    return cleaned_messages


def load_contacts(path=CONTACTS_FILE):
    if not path.is_file():
        raise FileNotFoundError(f"Contacts file not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None:
            raise ValueError(f"{path} is empty or has no CSV header.")

        missing_columns = {"name", "phone"}.difference(reader.fieldnames)
        if missing_columns:
            raise ValueError(
                f"{path} is missing required column(s): "
                f"{', '.join(sorted(missing_columns))}."
            )

        contacts = []
        seen_numbers = set()
        for row_number, row in enumerate(reader, start=2):
            name = (row.get("name") or "").strip()
            phone = (row.get("phone") or "").strip()
            if not name and not phone:
                continue
            if not name or not phone:
                raise ValueError(
                    f"Contacts CSV row {row_number}: name and phone are required."
                )
            if not PHONE_PATTERN.fullmatch(phone):
                raise ValueError(
                    f"Contacts CSV row {row_number}: phone must use international "
                    "format, for example +254712345678."
                )
            if phone in seen_numbers:
                raise ValueError(
                    f"Contacts CSV row {row_number}: duplicate phone number."
                )
            seen_numbers.add(phone)
            contacts.append({"name": name, "phone": phone})

    if not contacts:
        raise ValueError(f"No members found in {path}.")
    return contacts


def load_credentials():
    load_dotenv(ENV_FILE)
    username = os.getenv("SMS_USERNAME", "").strip()
    api_key = os.getenv("SMS_API_KEY", "").strip()
    sender_id = os.getenv("SMS_SENDER_ID", "").strip() or None
    missing = [
        key
        for key, value in (("SMS_USERNAME", username), ("SMS_API_KEY", api_key))
        if not value
    ]
    if missing:
        raise ValueError("Missing .env setting(s): " + ", ".join(missing))
    return username, api_key, sender_id


def send_sms_to_recipient(message, recipient, sender_id):
    recipients = [recipient]
    sender_id_fallback = False

    try:
        response = africastalking.SMS.send(
            message,
            recipients,
            sender_id=sender_id,
        )
    except (AfricasTalkingException, requests.RequestException) as exc:
        if (
            not sender_id
            or not isinstance(exc, AfricasTalkingException)
            or not is_sender_id_rejection(str(exc))
        ):
            raise SMSDeliveryError(f"provider request failed: {exc}") from exc
        response = send_without_sender_id(message, recipients, str(exc))
        sender_id_fallback = True

    try:
        response = decode_provider_response(response)
    except SMSDeliveryError:
        if not sender_id or sender_id_fallback or not is_sender_id_rejection(response):
            raise
        response = decode_provider_response(
            send_without_sender_id(message, recipients, response)
        )
        sender_id_fallback = True

    if sender_id and not sender_id_fallback:
        rejection_reason = provider_sender_id_rejection(response, len(recipients))
        if rejection_reason:
            response = decode_provider_response(
                send_without_sender_id(message, recipients, rejection_reason)
            )
            sender_id_fallback = True

    sms_data = response.get("SMSMessageData")
    if not isinstance(sms_data, dict):
        provider_error = next(
            (
                response[key]
                for key in ("error", "errorMessage", "message", "Message")
                if isinstance(response.get(key), str) and response[key].strip()
            ),
            None,
        )
        detail = (
            f" Provider error: {provider_error}"
            if provider_error
            else f" Response fields: {', '.join(sorted(response)) or '(none)'}."
        )
        raise SMSDeliveryError(
            f"provider response is missing the 'SMSMessageData' object.{detail}"
        )

    provider_message = sms_data.get("Message")
    provider_detail = (
        f" Provider message: {provider_message.strip()}."
        if isinstance(provider_message, str) and provider_message.strip()
        else ""
    )
    recipient_results = sms_data.get("Recipients")
    if not isinstance(recipient_results, list):
        result_type = (
            type(recipient_results).__name__
            if "Recipients" in sms_data
            else "missing"
        )
        raise SMSDeliveryError(
            "provider response field 'SMSMessageData.Recipients' "
            f"is {result_type}; expected a list.{provider_detail}"
        )
    if len(recipient_results) != 1:
        returned_details = []
        for index, result in enumerate(recipient_results):
            if not isinstance(result, dict):
                returned_details.append(
                    f"result {index + 1}: invalid ({type(result).__name__})"
                )
                continue
            status = result.get("status")
            detail = (
                status if isinstance(status, str) and status else "unknown status"
            )
            status_code = result.get("statusCode")
            if status_code is not None:
                detail += f" (provider code {status_code})"
            reason = result.get("message")
            if isinstance(reason, str) and reason.strip():
                detail += f": {reason.strip()}"
            returned_details.append(f"result {index + 1}: {detail}")
        results_detail = (
            f" Returned results: {'; '.join(returned_details)}."
            if returned_details
            else ""
        )
        raise SMSDeliveryError(
            f"provider returned {len(recipient_results)} recipient result(s) "
            "for 1 recipient."
            f"{results_detail}{provider_detail}"
        )

    failures = []
    result = recipient_results[0]
    if not isinstance(result, dict):
        failures.append(f"invalid recipient result ({type(result).__name__})")
    else:
        status = result.get("status")
        if not isinstance(status, str) or status.casefold() != "success":
            status = status or "unknown status"
            status_code = result.get("statusCode")
            if status_code is not None:
                status = f"{status} (provider code {status_code})"
            provider_reason = result.get("message")
            if isinstance(provider_reason, str) and provider_reason.strip():
                status = f"{status}: {provider_reason.strip()}"
            failures.append(status)
    if failures:
        raise SMSDeliveryError(
            "provider did not accept SMS: " + "; ".join(failures)
        )

    return sender_id_fallback


def send_reminder(message_template):
    if "{name}" not in message_template:
        raise ValueError(
            "Reminder message template must include the '{name}' placeholder."
        )

    contacts = load_contacts()
    username, api_key, sender_id = load_credentials()
    africastalking.initialize(username, api_key)

    failures = []
    sent_count = 0
    for contact in contacts:
        personalized_message = message_template.replace("{name}", contact["name"])
        try:
            sender_id_fallback = send_sms_to_recipient(
                personalized_message,
                contact["phone"],
                sender_id,
            )
        except SMSDeliveryError as exc:
            failures.append(f"{contact['name']}: {exc}")
            continue

        sent_count += 1
        if sender_id_fallback:
            sender_id = None

    if failures:
        raise SMSDeliveryError(
            "SMS delivery failed for: " + "; ".join(failures)
        )
    print(f"SMS accepted for {sent_count} member(s).")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Send scheduled chama reminders using Africa's Talking."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--meeting", action="store_true", help="Send the weekly reminder."
    )
    mode.add_argument(
        "--contribution", action="store_true", help="Send the monthly reminder."
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Validate contacts and credentials without sending SMS.",
    )
    args = parser.parse_args(argv)
    if not (args.meeting or args.contribution or args.check):
        parser.print_help()
        return

    try:
        if args.check:
            contacts = load_contacts()
            load_messages()
            load_credentials()
            print(
                f"Configuration is valid; {len(contacts)} member(s) found. "
                "No SMS sent."
            )
            return
        messages = load_messages()
        message_key = "meeting" if args.meeting else "contribution"
        send_reminder(messages[message_key])
    except (OSError, ValueError, SMSDeliveryError) as exc:
        try:
            log_sms_failure(exc)
        except OSError as log_error:
            print(
                f"SMS reminder failed: {exc}\n"
                f"Could not write SMS log ({SMS_LOG_FILE}): {log_error}",
                file=sys.stderr,
            )
        else:
            print(f"SMS reminder failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
    