"""Extract PDF text and create a configurable Excel workout report."""

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any


CONFIG_PATH = Path(__file__).with_suffix(".config.json")



class ConfigurationError(ValueError):
    """Raised when the client configuration is missing or invalid."""


def load_config(config_path: Path) -> dict[str, Any]:
    try:
        with config_path.open(encoding="utf-8") as config_file:
            config = json.load(config_file)
    except FileNotFoundError as exc:
        raise ConfigurationError(
            f"Configuration file not found: {config_path}. "
            "Keep the supplied JSON config beside this program."
        ) from exc
    except json.JSONDecodeError as exc:
        raise ConfigurationError(
            f"Configuration file is not valid JSON (line {exc.lineno}, "
            f"column {exc.colno}). Correct the file and try again."
        ) from exc
    except OSError as exc:
        raise ConfigurationError(f"Could not read the configuration file: {exc}") from exc

    if not isinstance(config, dict):
        raise ConfigurationError("The configuration file must contain a JSON object.")

    for key in (
        "input_pdf",
        "output_filename",
        "document_title",
        "analysis_heading",
        "analysis_prompt",
        "prepared_by_label",
        "date_label",
        "table_style",
        "table_item_heading",
        "table_details_heading",
    ):
        if not isinstance(config.get(key), str) or not config[key].strip():
            raise ConfigurationError(
                f"Configuration setting '{key}' must be a non-empty text value."
            )

    fallback_paths = config.get("pdf_fallback_paths")
    if (not isinstance(fallback_paths, list)
            or any(not isinstance(path, str) or not path.strip() for path in fallback_paths)):
        raise ConfigurationError(
            "Configuration setting 'pdf_fallback_paths' must be a list of non-empty paths."
        )

    if not isinstance(config.get("prepared_by"), str):
        raise ConfigurationError("Configuration setting 'prepared_by' must be text.")
    if not isinstance(config.get("output_directory"), str):
        raise ConfigurationError("Configuration setting 'output_directory' must be text.")

    output_filename = Path(config["output_filename"])
    if output_filename.name != config["output_filename"] or output_filename.suffix.lower() != ".xlsx":
        raise ConfigurationError(
            "Configuration setting 'output_filename' must be a file name ending in .xlsx."
        )

    ai_settings = config.get("ai")
    if not isinstance(ai_settings, dict):
        raise ConfigurationError("Configuration setting 'ai' must be an object.")
    if type(ai_settings.get("enabled")) is not bool:
        raise ConfigurationError("Configuration setting 'ai.enabled' must be true or false.")
    for key in ("model",):
        if not isinstance(ai_settings.get(key), str) or not ai_settings[key].strip():
            raise ConfigurationError(
                f"Configuration setting 'ai.{key}' must be a non-empty text value."
            )
    for key in ("max_tokens", "max_input_characters"):
        if type(ai_settings.get(key)) is not int or ai_settings[key] <= 0:
            raise ConfigurationError(
                f"Configuration setting 'ai.{key}' must be a positive whole number."
            )

    display_settings = config.get("display")
    if not isinstance(display_settings, dict):
        raise ConfigurationError("Configuration setting 'display' must be an object.")
    if (not isinstance(display_settings.get("separator_character"), str)
            or len(display_settings["separator_character"]) != 1):
        raise ConfigurationError(
            "Configuration setting 'display.separator_character' must be one character."
        )
    if (type(display_settings.get("separator_width")) is not int
            or display_settings["separator_width"] <= 0):
        raise ConfigurationError(
            "Configuration setting 'display.separator_width' must be a positive whole number."
        )
    for key in ("pages_label", "page_heading", "ai_heading", "source_label"):
        if not isinstance(display_settings.get(key), str) or not display_settings[key].strip():
            raise ConfigurationError(
                f"Configuration setting 'display.{key}' must be a non-empty text value."
            )
    try:
        display_settings["page_heading"].format(page=1)
    except (IndexError, KeyError, ValueError) as exc:
        raise ConfigurationError(
            "Configuration setting 'display.page_heading' must support {page}."
        ) from exc

    return config


def resolve_pdf_path(pdf_argument: Path | None, config: dict[str, Any]) -> Path:
    if pdf_argument is not None:
        candidates = [pdf_argument.expanduser()]
    else:
        configured_path = Path(config["input_pdf"]).expanduser()
        if not configured_path.is_absolute():
            configured_path = CONFIG_PATH.parent / configured_path
        candidates = [configured_path]
        for fallback_path in config["pdf_fallback_paths"]:
            fallback = Path(
                fallback_path.replace("{home}", str(Path.home()))
            ).expanduser()
            if not fallback.is_absolute():
                fallback = CONFIG_PATH.parent / fallback
            candidates.append(fallback)

    pdf_path = next((path for path in candidates if path.is_file()), None)
    if pdf_path is None:
        searched = ", ".join(str(path) for path in candidates)
        raise ValueError(
            f"PDF file not found. Checked: {searched}. Put the PDF at one of these "
            "locations, update the PDF paths in the config, or provide a PDF path "
            "when running the program."
        )
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"The selected file must have a .pdf extension: {pdf_path}")

    return pdf_path


def get_pdf_text(pdf_path: Path) -> list[str]:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError as exc:
        raise RuntimeError(
            "The PDF reader is not installed. Install the required packages using "
            "'python -m pip install pypdf openpyxl python-dotenv anthropic'."
        ) from exc

    try:
        reader = PdfReader(str(pdf_path))
        if reader.is_encrypted:
            raise ValueError(
                "This PDF is password-protected. Save an unlocked copy and try again."
            )
        if not reader.pages:
            raise ValueError("This PDF has no pages.")

        pages = []
        for page_number, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text()
            except (PdfReadError, ValueError, OSError) as exc:
                raise ValueError(
                    f"Could not read page {page_number} of the PDF. "
                    "Check that the file is not damaged."
                ) from exc
            pages.append(page_text or "")
    except (PdfReadError, OSError) as exc:
        raise ValueError(
            "The PDF could not be opened. Check that it is a valid, readable PDF."
        ) from exc

    return pages


def get_ai_summary(config: dict[str, Any], document_text: str) -> str:
    ai_settings = config["ai"]
    if not ai_settings["enabled"]:
        return "AI analysis is disabled in the config."

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return "AI analysis was skipped because ANTHROPIC_API_KEY is not set."

    try:
        import anthropic
    except ImportError as exc:
        raise RuntimeError(
            "AI analysis needs the Anthropic package. Install it using "
            "'python -m pip install anthropic'."
        ) from exc

    prompt = (
        f"{config['analysis_prompt']}\n\n"
        f"{document_text[:ai_settings['max_input_characters']]}"
    )
    try:
        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model=ai_settings["model"],
            max_tokens=ai_settings["max_tokens"],
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.APIError as exc:
        return f"AI analysis failed: {exc}"

    for content_block in response.content:
        if getattr(content_block, "type", None) == "text":
            return content_block.text
    return "AI analysis returned no text."


def create_report(
    config: dict[str, Any],
    pdf_path: Path,
    ai_text: str,
    page_texts: list[str],
) -> Path:
    try:
        import importlib

        openpyxl = importlib.import_module("openpyxl")
        openpyxl_styles = importlib.import_module("openpyxl.styles")
        openpyxl_utils = importlib.import_module("openpyxl.utils")
        Workbook = openpyxl.Workbook
        Alignment = openpyxl_styles.Alignment
        Font = openpyxl_styles.Font
        PatternFill = openpyxl_styles.PatternFill
        get_column_letter = openpyxl_utils.get_column_letter
    except ImportError as exc:
        raise RuntimeError(
            "The Excel workbook package is not installed. Install it using "
            "'python -m pip install openpyxl'."
        ) from exc

    display = config["display"]
    separator = display["separator_character"] * display["separator_width"]
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Workout"

    title_fill = PatternFill("solid", fgColor="1F4E78")
    header_fill = PatternFill("solid", fgColor="D9EAF7")

    worksheet["A1"] = config["document_title"]
    worksheet["A1"].font = Font(size=16, bold=True, color="FFFFFF")
    worksheet["A1"].fill = title_fill
    worksheet.merge_cells("A1:B1")

    metadata = [
        (config["prepared_by_label"], config["prepared_by"]),
        (config["date_label"], str(date.today())),
        (display["source_label"], str(pdf_path)),
    ]
    for row_number, (label, value) in enumerate(metadata, start=2):
        worksheet.cell(row=row_number, column=1, value=label)
        worksheet.cell(row=row_number, column=2, value=value)
        worksheet.cell(row=row_number, column=1).font = Font(bold=True)
        worksheet.cell(row=row_number, column=1).fill = header_fill

    analysis_row = len(metadata) + 3
    worksheet.cell(row=analysis_row, column=1, value=config["analysis_heading"])
    worksheet.cell(row=analysis_row, column=1).font = Font(size=12, bold=True)
    worksheet.cell(row=analysis_row, column=1).fill = title_fill
    worksheet.merge_cells(
        start_row=analysis_row,
        start_column=1,
        end_row=analysis_row,
        end_column=2,
    )

    worksheet.cell(row=analysis_row + 1, column=1, value=ai_text)
    worksheet.merge_cells(
        start_row=analysis_row + 1,
        start_column=1,
        end_row=analysis_row + 1,
        end_column=2,
    )
    worksheet.cell(row=analysis_row + 1, column=1).alignment = Alignment(
        wrap_text=True,
        vertical="top",
    )

    source_sheet = workbook.create_sheet("Extracted PDF")
    source_sheet.append([config["table_item_heading"], config["table_details_heading"]])
    source_sheet["A1"].font = Font(bold=True)
    source_sheet["B1"].font = Font(bold=True)
    source_sheet["A1"].fill = header_fill
    source_sheet["B1"].fill = header_fill
    for page_number, page_text in enumerate(page_texts, start=1):
        source_sheet.append([
            display["page_heading"].format(page=page_number),
            page_text,
        ])

    for sheet in (worksheet, source_sheet):
        sheet.freeze_panes = "A2"
        sheet.column_dimensions["A"].width = 24
        sheet.column_dimensions["B"].width = 100
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(
                    wrap_text=True,
                    vertical="top",
                )
        for column in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(column)].width = min(
                sheet.column_dimensions[get_column_letter(column)].width or 24,
                100,
            )

    output_directory = config["output_directory"]
    if output_directory:
        output_folder = Path(output_directory).expanduser()
        if not output_folder.is_absolute():
            output_folder = CONFIG_PATH.parent / output_folder
    else:
        output_folder = pdf_path.parent
    if not output_folder.is_dir():
        raise ValueError(
            f"Output folder does not exist: {output_folder}. "
            "Create it or correct 'output_directory' in the config."
        )

    output_path = output_folder / config["output_filename"]
    workbook.save(output_path)
    print(f"Workbook saved to: {output_path}")
    print(separator)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract PDF text and create an Excel workout report."
    )
    parser.add_argument(
        "pdf",
        nargs="?",
        type=Path,
        help="Optional path to a PDF (otherwise the configured PDF is used)",
    )
    args = parser.parse_args()

    try:
        from dotenv import load_dotenv
    except ImportError:
        pass
    else:
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    config = load_config(CONFIG_PATH)
    pdf_path = resolve_pdf_path(args.pdf, config)
    page_texts = get_pdf_text(pdf_path)
    page_count = len(page_texts)
    document_text = "\n".join(text for text in page_texts if text)
    display = config["display"]
    separator = display["separator_character"] * display["separator_width"]
    print(f"{display['pages_label']}: {page_count}")
    print(separator)

    if not document_text.strip():
        print("No selectable text was found. Scanned PDFs may need OCR first.")
    else:
        for page_number, page_text in enumerate(page_texts, start=1):
            if page_text:
                print(f"\n{display['page_heading'].format(page=page_number)}\n{page_text}")

    ai_text = get_ai_summary(config, document_text)
    print(f"\n{display['ai_heading']}:\n{ai_text}")
    print(separator)
    create_report(config, pdf_path, ai_text, page_texts)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ConfigurationError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    except OSError as exc:
        print(f"Error: Could not complete the report: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        print("Operation cancelled.", file=sys.stderr)
        raise SystemExit(130) from None
    except Exception as exc:
        print(
            f"Error: The program could not complete ({exc}). "
            "Check the config and files, then try again.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
