# PDF Analysis App

`wk6_day1_pdf.py`
The app accepts PDFs up to 16 MB and downloads the analysis as a Word document.
It uses the `ANTHROPIC_API_KEY` environment variable and does not save uploaded
PDFs to disk.

## Run locally

From this directory, install the app dependencies and set `ANTHROPIC_API_KEY`
in your environment. Start the development server with:

```powershell
python -m pip install -r requirements.txt
python -m flask --app wk6_day1_pdf run
```

## Deploy to Render

Push the repository changes to GitHub, then create a Render Blueprint from the
repository containing `render.yaml`. The blueprint configures the web service
and prompts for `ANTHROPIC_API_KEY`; enter the key as a Render secret and do not
commit it to the repository.
