import importlib.util
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


SCRIPT_PATH = Path(__file__).with_name("wk6_day1_pdf.py")
SPEC = importlib.util.spec_from_file_location("wk6_day1_pdf", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load script from {SCRIPT_PATH}")
wk6_day1_pdf = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wk6_day1_pdf)


class PdfUploadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = wk6_day1_pdf.app.test_client()

    def test_home_page_has_pdf_upload_form(self) -> None:
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'enctype="multipart/form-data"', response.data)
        self.assertIn(b'name="pdf"', response.data)
        self.assertIn(b'name="instruction"', response.data)

    def test_rejects_non_pdf_upload(self) -> None:
        response = self.client.post(
            "/",
            data={"pdf": (BytesIO(b"not a pdf"), "notes.txt")},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"must have a .pdf extension", response.data)

    def test_rejects_malformed_pdf_upload(self) -> None:
        response = self.client.post(
            "/",
            data={
                "pdf": (BytesIO(b"not a PDF document"), "broken.pdf"),
                "instruction": "Summarize this document.",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"could not be read as a PDF", response.data)

    def test_pdf_upload_previews_analysis_before_download(self) -> None:
        with (
            patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"}),
            patch.object(
                wk6_day1_pdf,
                "PdfReader",
                return_value=SimpleNamespace(
                    pages=[SimpleNamespace(extract_text=lambda: "PDF source text")]
                ),
            ),
            patch.object(
                wk6_day1_pdf,
                "analyze_document",
                return_value="Analysis of the source document.",
            ) as analyze_document,
        ):
            response = self.client.post(
                "/",
                data={
                    "pdf": (BytesIO(b"%PDF-test"), "constitution.pdf"),
                    "instruction": "Summarize member removal steps.",
                },
            )

        analyze_document.assert_called_once_with(
            "PDF source text", "Summarize member removal steps."
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/html")
        self.assertNotIn("Content-Disposition", response.headers)
        self.assertIn(b"Analysis preview", response.data)
        self.assertIn(b"Analysis of the source document.", response.data)
        self.assertIn(b'name="analysis"', response.data)

        download_response = self.client.post(
            "/download",
            data={
                "pdf_name": "constitution.pdf",
                "analysis": "Analysis of the source document.",
            },
        )
        self.assertEqual(download_response.status_code, 200)
        self.assertEqual(
            download_response.mimetype,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertIn(
            "constitution_analysis.docx",
            download_response.headers["Content-Disposition"],
        )
        from docx import Document

        report = Document(BytesIO(download_response.data))
        report_text = "\n".join(paragraph.text for paragraph in report.paragraphs)
        self.assertIn("Source PDF: constitution.pdf", report_text)
        self.assertIn("Analysis of the source document.", report_text)

    def test_download_rejects_missing_analysis(self) -> None:
        response = self.client.post(
            "/download",
            data={"pdf_name": "document.pdf", "analysis": ""},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"download request is incomplete", response.data)

    def test_upload_explains_when_ai_key_is_missing(self) -> None:
        with (
            patch.dict("os.environ", {}, clear=True),
            patch.object(
                wk6_day1_pdf,
                "PdfReader",
                return_value=SimpleNamespace(
                    pages=[SimpleNamespace(extract_text=lambda: "PDF source text")]
                ),
            ),
        ):
            response = self.client.post(
                "/",
                data={
                    "pdf": (BytesIO(b"%PDF-test"), "constitution.pdf"),
                    "instruction": "Summarize this document.",
                },
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"ANTHROPIC_API_KEY", response.data)

    def test_requires_analysis_instructions(self) -> None:
        response = self.client.post(
            "/",
            data={"pdf": (BytesIO(b"%PDF-test"), "document.pdf")},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Enter instructions", response.data)

    def test_analysis_uses_instruction_from_dashboard(self) -> None:
        create_message = Mock(
            return_value=SimpleNamespace(
                content=[SimpleNamespace(type="text", text="Analysis result")]
            )
        )
        client = SimpleNamespace(
            messages=SimpleNamespace(create=create_message)
        )
        with (
            patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"}),
            patch.object(wk6_day1_pdf.anthropic, "Anthropic", return_value=client),
        ):
            result = wk6_day1_pdf.analyze_document(
                "Source PDF contents", "List the important dates."
            )

        self.assertEqual(result, "Analysis result")
        prompt = create_message.call_args.kwargs["messages"][0]["content"]
        self.assertIn("List the important dates.", prompt)
        self.assertIn("Source PDF contents", prompt)
        self.assertNotIn("removing a member", prompt)


if __name__ == "__main__":
    unittest.main()
