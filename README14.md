# PDF-to-Word Review Service

## What the service does

It reads selectable text from one PDF, shows the page text, optionally sends
the configured prompt and text to Anthropic for an AI summary, and saves a
Word report beside the PDF. It does not perform OCR; scanned PDFs may need
text recognition first.

## Who it is for

It is for association or organization staff who need to review rules in
constitutions and prepare a first-pass report about membership or leadership
procedures. Staff must verify the output against the original document.

## What it replaces

It reduces manual page counting, copying PDF text, and preparing a first-draft
Word report. It does not replace legal advice, staff review, or decisions.

## Cost and monthly maintenance

Setup costs 15,000 one time. Monthly maintenance costs 2,500. Anthropic API
usage is a separate provider charge when AI analysis is enabled.

## Setup and use (three steps)

1. **Install Python and the required packages.** Install Python 3.10 or later.
   Open PowerShell in the project folder and run:

   ```powershell
   python -m pip install pypdf python-docx python-dotenv anthropic
   ```

2. **Add your PDF and set your preferences.** Put the PDF in
   `Week6_Documents`, then open
   `Week6_Documents\wk6_day3_Productizing.config.json` in a text editor. Change
   `input_pdf` to the PDF file name, and update the report title, author, AI
   prompt, output folder, or other settings if desired. Leave `output_directory`
   empty to save the report beside the PDF. AI is off by default. To enable it,
   set `ai.enabled` to `true` in the config and create a `.env` file in the
   project folder containing `ANTHROPIC_API_KEY=your_key`. Keep this key
   private. Without AI, the text extraction and Word report still work.

3. **Run the program.** From the project folder, run:

   ```powershell
   python .\Week6_Documents\wk6_day3_Productizing.py
   ```

   The Word report is saved beside the PDF using the configured output name.
   To select a different PDF for one run, add its quoted path after the script
   name.

If anything is misconfigured or a file cannot be read, the program prints a
plain-language error and exits without a Python traceback. Documents sent for
AI analysis are shared with Anthropic, so only use this option when permitted
by your organization's privacy rules.