# PDF Analysis App

The dashboard lets you choose a PDF from your device, enter analysis instructions,
preview the generated analysis, and then download it as a Word document. It
accepts PDFs up to 16 MB and does not save uploaded PDFs to disk. The command-line
mode requires an explicit PDF path and `--instruction`.

## Run locally

From this directory, install the app dependencies and set `ANTHROPIC_API_KEY`
in your environment. Start the development server with:

```powershell
python -m pip install -r requirements.txt
python -m flask --app wk6_day1_pdf run
```

On the dashboard, choose the PDF and enter what the AI should analyze. For CLI
use, pass both the file path and instruction:

```powershell
python wk6_day1_pdf.py "C:\path\to\file.pdf" --instruction "Summarize the key points."
```

## Deploy to Render

Push the repository changes to GitHub, then create a Render Blueprint from the
repository containing `render.yaml`. The blueprint configures the web service
and prompts for `ANTHROPIC_API_KEY`; enter the key as a Render secret and do not
commit it to the repository.
