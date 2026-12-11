# Scheduled SMS reminders

The GitHub Actions workflow named **Scheduled SMS Reminders** checks the
schedule every 15 minutes. It reads the reminder days and times from
`Week5_Automation/sms_messages.json`, using East Africa Time
(`Africa/Nairobi`, UTC+3). A reminder is sent on the first poll at or after its
configured time, so it may be up to 15 minutes late; GitHub Actions can also
delay scheduled runs.

## Configure GitHub Actions

1. Edit `Week5_Automation/sms_messages.json` to change a reminder's `message`,
   `time`, frequency, or day. Times use 24-hour EAT. No workflow edit is needed
   for schedule changes; the workflow polls every 15 minutes and reads this
   file. Keep the `{name}` placeholder for personalized delivery.
2. Add these repository Actions secrets in GitHub:
   - `SMS_USERNAME`
   - `SMS_API_KEY`
   - `SMS_SENDER_ID` (optional)
   - `SMS_CONTACTS_CSV` (the complete contacts CSV, including the `name,phone`
     header). Keep phone numbers in secrets rather than committing the contacts
     file.
   If the provider explicitly rejects a configured sender ID, the script retries
   once without it, provided no recipient was already accepted.
3. Push the workflow to the repository's default branch. Scheduled workflows
   only run from the default branch.
4. To test manually, open **Actions → Scheduled SMS Reminders → Run workflow**
   and select either `meeting` or `contribution`.

The workflow's fixed 15-minute polling interval does not change when reminder
times are edited. A cached send-state prevents already accepted recipients
from receiving the same scheduled reminder again; failed recipients can be
retried on a later poll. The optional local Windows Task Scheduler installer
also reads the schedule from `sms_messages.json` and requires the computer's
time zone to be set to East Africa Time.

Failed runs write a timestamped reason to `Week5_Automation/sms_run.log`. The
workflow uploads that file as an artifact when it exists; the same reason is
also visible in the run log.
