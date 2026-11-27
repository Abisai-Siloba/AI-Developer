"""Extract text from a PDF file and optionally analyze it with Anthropic."""

import argparse
import os
import sys
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:
    raise SystemExit(
        "Missing dependency 'pypdf'. Install it with: python -m pip install pypdf"
    )

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None
separator = "=" * 140

def resolve_pdf_path(pdf_argument: Path | None, parser: argparse.ArgumentParser) -> Path:
    filename = "CONSTITUTION_MAUTUMA_ONE_NEW.pdf"
    candidates = ([pdf_argument.expanduser()] if pdf_argument else []) + [
        Path(__file__).with_name(filename),
        Path.home() / "OneDrive" / "Desktop" / "Mautuma" / filename,   # c:\Users\User\OneDrive\Desktop\Mautuma\CONSTITUTION_MAUTUMA_ONE_NEW.pdf
    ]
    pdf_path = next((path for path in candidates if path.is_file()), None)

    if pdf_path is None:
        searched = ", ".join(str(path) for path in candidates)
        parser.error(f"PDF file not found. Searched: {searched}")

    return pdf_path


def main() -> None:
    if load_dotenv is not None:
        load_dotenv()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    parser = argparse.ArgumentParser(description="Read page count and text from a PDF")
    parser.add_argument("pdf", nargs="?", type=Path, help="Path to the PDF file")
    args = parser.parse_args()

    pdf_path = resolve_pdf_path(args.pdf, parser)
    reader = PdfReader(str(pdf_path))
    print(f"Pages: {len(reader.pages)}")
    print(separator)

    document_text = ""
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text()
        if text:
            document_text += text + "\n"
            print(f"\n--- Page {page_number} ---\n{text}")
            print(separator)
        

    ai_text = "AI extraction was not generated."
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("\nAI extraction skipped: ANTHROPIC_API_KEY is not set.")
    else:
        try:
            import anthropic
        except ImportError:
            raise SystemExit(
                "Missing dependency 'anthropic'. "
                "Install it with: python -m pip install anthropic"
            )

        client = anthropic.Anthropic(api_key=api_key)
        try:
            response = client.messages.create(
                model="claude-haiku-4-5",
                max_tokens=512,
                messages=[{
                    "role": "user",
                    "content": (
                        "highlight the process of removal of a member and a leader:\n\n"
                        f"{document_text[:12000]}"
                    ),
                }],
            )
        except anthropic.APIError as exc:
            ai_text = f"AI extraction failed: {exc}"
            print("\n" + ai_text)
        else:
            ai_text = response.content[0].text
            print("\nAI extraction:\n" + ai_text)
        print(separator)

    try:
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT
    except ImportError:
        raise SystemExit(
            "Missing dependency 'python-docx'. "
            "Install it with: python -m pip install python-docx"
        )

    from datetime import date

    doc = Document()
    doc.add_heading("CONSTITUTION_MAUTUMA_ONE_EDIT", level=1)
    doc.add_paragraph(f"Prepared by: Abisai")
    doc.add_paragraph(f"Date: {date.today()}")
    doc.add_paragraph(f"Source PDF: {pdf_path.name}")
    doc.add_heading("highlight the process of removal of a member and a leader", level=2)
    doc.add_paragraph(ai_text)

    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.rows[0].cells[0].text = "Item"
    table.rows[0].cells[1].text = "Details"
    source_row = table.add_row().cells
    source_row[0].text = "Source document"
    source_row[1].text = str(pdf_path)

    output_path = pdf_path.parent / "CONSTITUTION_MAUTUMA_ONE_EDIT"
    doc.save(output_path)
    print(f"Document saved to: {output_path}")
    print(separator)


if __name__ == "__main__":
    main()
