''' SMS AUTOMATION '''

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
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
SCHEDULE_TIME_ZONE = "Africa/Nairobi"
EAT = timezone(timedelta(hours=3), "EAT")
WEEKDAYS = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}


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
    configuration = load_sms_configuration(path)
    return {
        key: reminder["message"]
        for key, reminder in configuration.items()
    }


def load_sms_configuration(path=MESSAGES_FILE):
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

    cleaned_configuration = {}
    for key in required_messages:
        message_config = messages[key]
        schedule = None
        if isinstance(message_config, dict):
            if messages.get("timezone") != SCHEDULE_TIME_ZONE:
                raise ValueError(
                    f"{path}: timezone must be '{SCHEDULE_TIME_ZONE}' "
                    "for scheduled reminders."
                )
            validate_schedule(message_config, key, path)
            message = message_config.get("message")
            schedule = {
                field: message_config[field]
                for field in ("frequency", "daysOfWeek", "daysOfMonth", "time")
                if field in message_config
            }
        else:
            message = message_config
        if not isinstance(message, str) or not message.strip():
            raise ValueError(f"{path}: '{key}' message must be a non-empty string.")
        if "{name}" not in message:
            raise ValueError(
                f"{path}: '{key}' message must include the '{{name}}' placeholder."
            )
        cleaned_configuration[key] = {
            "message": message.strip(),
            "schedule": schedule,
        }
    return cleaned_configuration


def validate_schedule(schedule, key, path):
    time_value = schedule.get("time")
    if not isinstance(time_value, str) or not re.fullmatch(
        r"(?:[01]\d|2[0-3]):[0-5]\d", time_value
    ):
        raise ValueError(
            f"{path}: '{key}' time must use 24-hour HH:mm format in "
            f"{SCHEDULE_TIME_ZONE}."
        )

    frequency = schedule.get("frequency")
    if frequency == "weekly":
        days = schedule.get("daysOfWeek")
        if (
            not isinstance(days, list)
            or not days
            or any(
                not isinstance(day, str) or day.casefold() not in WEEKDAYS
                for day in days
            )
        ):
            raise ValueError(
                f"{path}: '{key}' weekly schedule must include valid daysOfWeek."
            )
    elif frequency == "monthly":
        days = schedule.get("daysOfMonth")
        if (
            not isinstance(days, list)
            or not days
            or any(type(day) is not int or day < 1 or day > 31 for day in days)
        ):
            raise ValueError(
                f"{path}: '{key}' monthly schedule must include daysOfMonth "
                "from 1 to 31."
            )
    else:
        raise ValueError(
            f"{path}: '{key}' frequency must be 'weekly' or 'monthly'."
        )


def load_schedule_state(path):
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as state_file:
        state = json.load(state_file)
    if not isinstance(state, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    for key, record in state.items():
        if (
            key not in {"meeting", "contribution"}
            or not isinstance(record, dict)
            or not isinstance(record.get("occurrence"), str)
            or not isinstance(record.get("accepted_phones"), list)
            or any(not isinstance(phone, str) for phone in record["accepted_phones"])
        ):
            raise ValueError(f"{path} contains invalid schedule state for '{key}'.")
    return state


def save_schedule_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(path.name + ".tmp")
    with temporary_path.open("w", encoding="utf-8") as state_file:
        json.dump(state, state_file, indent=2)
        state_file.write("\n")
    temporary_path.replace(path)
    (path.parent / "updated").write_text("updated\n", encoding="utf-8")


def scheduled_occurrence(schedule, now):
    if now.tzinfo is None:
        raise ValueError("Schedule checks require a timezone-aware datetime.")
    local_now = now.astimezone(EAT)
    scheduled_hour, scheduled_minute = map(int, schedule["time"].split(":"))
    if (local_now.hour, local_now.minute) < (scheduled_hour, scheduled_minute):
        return None

    if schedule["frequency"] == "weekly":
        days = {day.casefold() for day in schedule["daysOfWeek"]}
        if local_now.strftime("%A").casefold() not in days:
            return None
        return local_now.date().isoformat()

    if local_now.day not in schedule["daysOfMonth"]:
        return None
    return local_now.date().isoformat()


def run_scheduled_reminders(configuration, state_path, now=None):
    current_time = now or datetime.now(EAT)
    state = load_schedule_state(state_path)
    due_count = 0

    for key, reminder in configuration.items():
        schedule = reminder["schedule"]
        if schedule is None:
            raise ValueError(
                f"'{key}' has no schedule; scheduled mode requires schedule "
                "fields in sms_messages.json."
            )
        occurrence = scheduled_occurrence(schedule, current_time)
        if occurrence is None:
            continue

        record = state.get(key)
        if not record or record["occurrence"] != occurrence:
            record = {"occurrence": occurrence, "accepted_phones": []}
        accepted_phones = set(record["accepted_phones"])

        def remember_accepted(contact, reminder_key=key, current_record=record):
            phone = contact["phone"]
            if phone not in accepted_phones:
                accepted_phones.add(phone)
                current_record["accepted_phones"].append(phone)
                state[reminder_key] = current_record
                save_schedule_state(state_path, state)

        send_reminder(
            reminder["message"],
            skip_phones=accepted_phones,
            on_accepted=remember_accepted,
        )
        due_count += 1

    if due_count == 0:
        print("No SMS reminders are due.")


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


def send_reminder(message_template, skip_phones=None, on_accepted=None):
    if "{name}" not in message_template:
        raise ValueError(
            "Reminder message template must include the '{name}' placeholder."
        )

    contacts = load_contacts()
    skipped = skip_phones or set()
    pending_contacts = [
        contact for contact in contacts if contact["phone"] not in skipped
    ]
    if not pending_contacts:
        print("SMS already accepted for all scheduled contacts.")
        return

    username, api_key, sender_id = load_credentials()
    africastalking.initialize(username, api_key)

    failures = []
    sent_count = 0
    for contact in pending_contacts:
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
        if on_accepted is not None:
            on_accepted(contact)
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
    mode.add_argument(
        "--scheduled",
        action="store_true",
        help="Send any reminders due according to sms_messages.json.",
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        help="Persistent schedule state file required with --scheduled.",
    )
    args = parser.parse_args(argv)
    if not (args.meeting or args.contribution or args.check or args.scheduled):
        parser.print_help()
        return
    if args.scheduled and args.state_file is None:
        parser.error("--state-file is required with --scheduled.")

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
        if args.scheduled:
            configuration = load_sms_configuration()
            run_scheduled_reminders(configuration, args.state_file)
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
    