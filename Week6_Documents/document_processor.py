"""Batch-process PDFs in a folder and write a summary CSV."""

import argparse
import csv
import sys
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Index PDF files in a folder and write a summary CSV."
    )
    parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=Path.home() / "Downloads",
        help="Folder containing PDFs (defaults to your Downloads folder)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path.cwd() / "files_index.csv",
        help="CSV output path (defaults to files_index.csv in the current folder)",
    )
    args = parser.parse_args()

    pdf_folder = args.folder.expanduser()
    if not pdf_folder.is_dir():
        parser.error(f"PDF folder not found: {pdf_folder}")

    results = []
    pdf_paths = sorted(
        (path for path in pdf_folder.iterdir()
         if path.is_file() and path.suffix.lower() == ".pdf"),
        key=lambda path: path.name.lower(),
    )

    for path in pdf_paths:
        try:
            reader = PdfReader(str(path))
            text = " ".join(page.extract_text() or "" for page in reader.pages)
        except (OSError, PdfReadError, FileNotDecryptedError) as exc:
            print(f"Skipping {path.name}: {exc}", file=sys.stderr)
            continue

        results.append({
            "file": path.name,
            "pages": len(reader.pages),
            "chars": len(text),
            "preview": " ".join(text.split())[:100],
        })

    try:
        with args.output.open("w", newline="", encoding="utf-8-sig") as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=["file", "pages", "chars", "preview"],
            )
            writer.writeheader()
            writer.writerows(results)
    except OSError as exc:
        parser.error(f"Could not write CSV to {args.output}: {exc}")

    print(f"Indexed {len(results)} of {len(pdf_paths)} PDF files.")
    print(f"CSV saved to: {args.output}")


if __name__ == "__main__":
    main()
