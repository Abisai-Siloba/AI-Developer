# Scheduled SMS reminders

The GitHub Actions workflow named **Scheduled SMS Reminders** runs the meeting
reminder every Friday at 12:40 UTC and the contribution reminder on the 5th of
each month at 05:30 UTC. These correspond to 15:40 and 08:30 in East Africa
Time (UTC+3). GitHub Actions uses UTC and may start scheduled runs a little
after the requested time.

## Configure GitHub Actions

1. Keep both reminder messages in `sms_messages.json` and include the
   `{name}` placeholder where the member's name should appear. The script sends
   each contact a personalized message.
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

The schedule is configured by the UTC cron expressions in
`.github/workflows/scheduled_sms_reminders.yml`. Editing
`Week5_Automation/sms_schedule.json` does not change the GitHub Actions
schedule; update the workflow cron expressions when changing the GitHub
schedule. The JSON file is only used by the optional local Windows Task
Scheduler installer.

Failed runs write a timestamped reason to `Week5_Automation/sms_run.log`. The
workflow uploads that file as an artifact when it exists; the same reason is
also visible in the run log.
