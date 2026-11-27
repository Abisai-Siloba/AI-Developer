# PDF Processing: Saving Staff Time

This guide covers setup and use of
`Week6_Documents\wk6_day1_pdf.py`, a tool that helps staff review credit
documents with less repetitive manual work.

## How it helps staff

Reviewing a PDF manually can require opening the file, checking its length,
searching through pages, and copying information into notes. This tool
automates the initial document-reading steps and can provide an AI-generated
overview when enabled.

That can help staff:

- Spend less time counting pages and copying text by hand.
- Get a quicker first look at a document before carrying out a detailed review.
- Follow a more consistent initial review process across similar documents.
- Reduce repetitive clerical work and the rework caused by manual copying.
- Direct more working time to customers, follow-ups, verification, and other
  tasks that require staff judgment.
- Prioritize which documents or customer requests need attention first.

The tool processes one PDF each time it is run. It supports staff; it does not
replace checking source information or making business decisions. The amount
of time saved depends on the document and the review required.
It saves 45 minutes of staffs analysing the document to less than 10 minutes

## Setup on Windows

Use Python 3.10 or later. Open PowerShell in the repository root and create an
environment with the required packages:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install pypdf python-docx python-dotenv anthropic
```

The script uses `pypdf` to read PDFs and `python-docx` for its Word-file
functionality. `python-dotenv` and `anthropic` enable optional AI analysis.

### Optional AI setup

To enable AI analysis, create a `.env` file in the repository root:

```text
ANTHROPIC_API_KEY=your_anthropic_api_key
```

The repository `.gitignore` excludes `.env`. Keep the key private; do not
commit it, put it in source code, or expose it in screenshots or logs. Without
the key, the script can still extract and display PDF text.

## Use

Run the script from the repository root. It looks for `crb report.pdf` beside
the script or in `OneDrive\Desktop\OTHERS` by default:

```powershell
.\.venv\Scripts\python.exe .\Week6_Documents\wk6_day1_pdf.py
```

To use a PDF in another location, pass its path in quotes:

```powershell
.\.venv\Scripts\python.exe .\Week6_Documents\wk6_day1_pdf.py "C:\Users\User\Documents\credit-file.pdf"
```

## Staff review and privacy

- Staff should verify extracted details against the original document. Treat
  AI-generated observations as suggestions, not as financial advice or an
  automatic basis for decisions.
- With an Anthropic API key configured, the script sends up to the first
  12,000 characters extracted from the PDF to Anthropic. Credit documents may
  contain sensitive personal and financial information. Use AI only when staff
  are authorized to share that information and organizational policies permit
  it. Check the provider's current privacy terms and charges.
- This tool does not perform OCR. Scanned or image-only PDFs may yield little
  or no text.
- If the PDF is not found, provide its full path as shown above.
- If a package is missing, install it in `.venv` using the setup command.
