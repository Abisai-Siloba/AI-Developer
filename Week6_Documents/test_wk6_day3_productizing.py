import importlib.util
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook


SCRIPT_PATH = Path(__file__).with_name("wk6_day3_Productizing.py")
SPEC = importlib.util.spec_from_file_location("productizing", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load script from {SCRIPT_PATH}")
productizing = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(productizing)


class ProductizingTests(unittest.TestCase):
    def test_create_report_saves_xlsx_workbook(self) -> None:
        config = productizing.load_config(productizing.CONFIG_PATH)

        with tempfile.TemporaryDirectory() as temporary_directory:
            pdf_path = Path(temporary_directory) / "workout.pdf"
            pdf_path.write_bytes(b"%PDF-test")

            output_path = productizing.create_report(
                config,
                pdf_path,
                "Total: 100",
                ["Page one text"],
            )

            self.assertEqual(output_path.suffix.lower(), ".xlsx")
            self.assertTrue(output_path.is_file())

            workbook = load_workbook(output_path)
            self.assertEqual(workbook.sheetnames, ["Workout", "Extracted PDF"])
            self.assertEqual(workbook["Workout"]["A7"].value, "Total: 100")
            self.assertEqual(
                workbook["Extracted PDF"]["B2"].value,
                "Page one text",
            )


if __name__ == "__main__":
    unittest.main()
