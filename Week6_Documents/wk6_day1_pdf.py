"""Extract and analyze a PDF file, with a web upload form and CLI."""

import argparse
import logging
import os
import sys
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import anthropic
from flask import Flask, render_template_string, request, send_file
from pypdf import PdfReader
from pypdf.errors import EmptyFileError, FileNotDecryptedError, PdfReadError
from werkzeug.utils import secure_filename

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv()


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
logger = logging.getLogger(__name__)
SEPARATOR = "=" * 140

HTML_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>PDF Analysis</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 720px; margin: 48px auto;
               padding: 0 20px; color: #1f2937; line-height: 1.5; }
        main { padding: 28px; border: 1px solid #e5e7eb; border-radius: 12px; }
        form { display: grid; gap: 16px; }
        button { width: fit-content; padding: 11px 18px; border: 0; border-radius: 6px;
                 background: #2563eb; color: white; font-size: 1rem; cursor: pointer; }
        .error { padding: 12px; border-radius: 6px; background: #fee2e2; color: #991b1b; }
        .preview { padding: 16px; border: 1px solid #e5e7eb; border-radius: 6px;
                   background: #f9fafb; white-space: pre-wrap; overflow-wrap: anywhere; }
    </style>
</head>
<body>
    <main>
        <h1>Analyze a PDF</h1>
        <p>Select a PDF from your device, enter analysis instructions, and download
           the result as a Word document.</p>
        {% if error %}<p class="error" role="alert">{{ error }}</p>{% endif %}
        <form method="post" enctype="multipart/form-data">
            <label for="pdf">PDF document</label>
            <input id="pdf" name="pdf" type="file" accept=".pdf,application/pdf" required>
            <label for="instruction">Analysis instructions</label>
            <textarea id="instruction" name="instruction" rows="5"
                placeholder="Tell the AI what to analyze in this document." required></textarea>
            <button type="submit">Analyze PDF</button>
        </form>
        {% if analysis %}
            <section aria-labelledby="preview-title">
                <h2 id="preview-title">Analysis preview</h2>
                <p><strong>Source PDF:</strong> {{ pdf_name }}</p>
                <div class="preview">{{ analysis }}</div>
                <form method="post" action="{{ url_for('download_analysis') }}">
                    <input type="hidden" name="pdf_name" value="{{ pdf_name }}">
                    <input type="hidden" name="analysis" value="{{ analysis }}">
                    <button type="submit">Download analysis</button>
                </form>
            </section>
        {% endif %}
    </main>
</body>
</html>
"""


def resolve_pdf_path(pdf_argument: Path, parser: argparse.ArgumentParser) -> Path:
    pdf_path = pdf_argument.expanduser()
    if not pdf_path.is_file():
        parser.error(f"PDF file not found: {pdf_path}")
    return pdf_path


def extract_pdf_pages(pdf_source: Path | BinaryIO) -> list[str]:
    reader = PdfReader(pdf_source)
    return [page.extract_text() or "" for page in reader.pages]


def analyze_document(document_text: str, instruction: str) -> str:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not configured. Add it to the Render "
            "environment variables and try again."
        )

    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5"),
        max_tokens=1024,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Analysis instructions:\n{instruction.strip()}\n\n"
                    "Document text:\n"
                    f"{document_text[:12000]}"
                ),
            }
        ],
    )
    analysis = "\n".join(
        block.text
        for block in response.content
        if getattr(block, "type", None) == "text"
    )
    if not analysis.strip():
        raise RuntimeError("The AI provider returned an empty analysis.")
    return analysis


def create_analysis_report(pdf_name: str, analysis: str) -> BytesIO:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'python-docx'. Install it with: "
            "python -m pip install python-docx"
        ) from exc

    doc = Document()
    doc.add_heading("PDF Analysis", level=1)
    doc.add_paragraph(f"Prepared: {date.today()}")
    doc.add_paragraph(f"Source PDF: {pdf_name}")
    doc.add_heading("Analysis", level=2)
    doc.add_paragraph(analysis)
    output = BytesIO()
    doc.save(output)
    output.seek(0)
    return output


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "GET":
        return render_template_string(
            HTML_TEMPLATE, error=None, analysis=None, pdf_name=None
        )

    pdf_upload = request.files.get("pdf")
    if pdf_upload is None or not pdf_upload.filename:
        return render_template_string(
            HTML_TEMPLATE, error="Choose a PDF file to upload."
        ), 400
    if Path(pdf_upload.filename).suffix.lower() != ".pdf":
        return render_template_string(
            HTML_TEMPLATE, error="The uploaded file must have a .pdf extension."
        ), 400

    instruction = request.form.get("instruction", "").strip()
    if not instruction:
        return render_template_string(
            HTML_TEMPLATE, error="Enter instructions for analyzing the PDF."
        ), 400

    try:
        pages = extract_pdf_pages(pdf_upload.stream)
    except (EmptyFileError, FileNotDecryptedError, PdfReadError, ValueError) as exc:
        logger.info("Rejected invalid PDF upload %r: %s", pdf_upload.filename, exc)
        return render_template_string(
            HTML_TEMPLATE, error="The uploaded file could not be read as a PDF."
        ), 400

    document_text = "\n".join(page for page in pages if page)
    if not document_text.strip():
        return render_template_string(
            HTML_TEMPLATE, error="No readable text was found in the uploaded PDF."
        ), 400

    if not os.getenv("ANTHROPIC_API_KEY"):
        return render_template_string(
            HTML_TEMPLATE,
            error=(
                "ANTHROPIC_API_KEY is not configured. Add it to the Render "
                "environment variables and try again."
            ),
        ), 503

    try:
        analysis = analyze_document(document_text, instruction)
    except anthropic.APIError:
        logger.exception("AI provider request failed for %r", pdf_upload.filename)
        return render_template_string(
            HTML_TEMPLATE,
            error="The AI analysis request failed. Check the API key and try again.",
        ), 502
    except RuntimeError as exc:
        logger.error("PDF analysis failed: %s", exc)
        return render_template_string(HTML_TEMPLATE, error=str(exc)), 500

    return render_template_string(
        HTML_TEMPLATE,
        error=None,
        analysis=analysis,
        pdf_name=pdf_upload.filename,
    )


@app.route("/download", methods=["POST"])
def download_analysis():
    pdf_name = secure_filename(request.form.get("pdf_name", "").strip())
    analysis = request.form.get("analysis", "").strip()
    if not pdf_name or Path(pdf_name).suffix.lower() != ".pdf" or not analysis:
        return render_template_string(
            HTML_TEMPLATE, error="The analysis download request is incomplete."
        ), 400

    try:
        report = create_analysis_report(pdf_name, analysis)
    except RuntimeError as exc:
        logger.error("Could not create analysis document: %s", exc)
        return render_template_string(HTML_TEMPLATE, error=str(exc)), 500

    safe_stem = Path(pdf_name).stem or "document"
    return send_file(
        report,
        mimetype=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        as_attachment=True,
        download_name=f"{safe_stem}_analysis.docx",
    )


@app.errorhandler(413)
def file_too_large(_error):
    logger.info("Rejected oversized PDF upload: %s", _error)
    return render_template_string(
        HTML_TEMPLATE, error="The PDF is too large. Maximum upload size is 16 MB."
    ), 413


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    parser = argparse.ArgumentParser(description="Read and analyze a PDF")
    parser.add_argument("pdf", type=Path, help="Path to the PDF file")
    parser.add_argument(
        "--instruction",
        required=True,
        help="Instructions for analyzing the PDF",
    )
    args = parser.parse_args()

    pdf_path = resolve_pdf_path(args.pdf, parser)
    pages = extract_pdf_pages(pdf_path)
    print(f"Pages: {len(pages)}")
    print(SEPARATOR)

    document_text = "\n".join(page for page in pages if page)
    for page_number, text in enumerate(pages, start=1):
        if text:
            print(f"\n--- Page {page_number} ---\n{text}")
            print(SEPARATOR)

    try:
        analysis = analyze_document(document_text, args.instruction)
    except RuntimeError as exc:
        analysis = f"AI extraction was not generated: {exc}"
        print("\n" + analysis)
    else:
        print("\nAI analysis:\n" + analysis)
    print(SEPARATOR)

    report = create_analysis_report(pdf_path.name, analysis)
    output_path = pdf_path.with_name(f"{pdf_path.stem}_analysis.docx")
    output_path.write_bytes(report.getvalue())
    print(f"Document saved to: {output_path}")
    print(SEPARATOR)


if __name__ == "__main__":
    main()
