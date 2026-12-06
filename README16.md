# Week 7: Core Report Generator

## Progress note

The core weekly sales report feature is built. It calculates the total sales
value, ranks the accounts by amount, and prints the top three in a formatted
report.

## What it does

The script takes sales rows containing a `client` name and `amount`, calculates
the weekly total, sorts the accounts by sales amount, and formats the top three
accounts for the client.

## Setup

1. Install Python 3.10 or later.
2. Open PowerShell in the repository folder and install the required packages:

   ```powershell
   python -m pip install python-dotenv schedule
   ```

3. Create a `.env` file in the repository folder if it does not already exist.
4. Add the Gmail sender, App Password, and exactly three manager email addresses:

   ```text
   GMAIL_ADDRESS=your-address@gmail.com
   GMAIL_APP_PASSWORD=your-google-app-password
   MANAGER_EMAILS=manager1@example.com,manager2@example.com,manager3@example.com
   ```

Keep credentials private and do not commit the `.env` file. The Gmail account
must use a Google 16-character App Password. To use SMTP delivery, two-step
verification must be enabled on the Gmail account.

## Run it

From the repository folder, run:

```powershell
python .\Week7_Client_project\wk7_day3_testing_the_core.py --send-now
```

To print the sample report and send it as a test push:

```powershell
python .\Week7_Client_project\wk7_day3_testing_the_core.py --test
```

To start the Monday 8:00 AM scheduler:

```powershell
python .\Week7_Client_project\wk7_day3_testing_the_core.py --schedule
```

Keep the scheduler process running on a machine that is powered on and connected to the internet.

## Check problems
Check `automation.log` for the error message, then WhatsApp me at +254 711000000