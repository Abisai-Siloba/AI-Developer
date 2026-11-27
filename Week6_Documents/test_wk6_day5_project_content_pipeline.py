import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).with_name(
    "wk6_day5_Project_content_pipeline.py"
)
SPEC = importlib.util.spec_from_file_location("advanced_ai_application", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load script from {SCRIPT_PATH}")
advanced_ai_application = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(advanced_ai_application)


class AdvancedAIApplicationTests(unittest.TestCase):
    def test_home_route_renders_form(self) -> None:
        response = advanced_ai_application.app.test_client().get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'name="topic"', response.data)

    def test_home_route_runs_pipeline_for_submitted_topic(self) -> None:
        with patch.object(
            advanced_ai_application,
            "run_pipeline",
            return_value="generated package",
        ) as run_pipeline:
            response = advanced_ai_application.app.test_client().post(
                "/",
                data={"topic": "Kenyan agriculture"},
            )

        run_pipeline.assert_called_once_with("Kenyan agriculture")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"generated package", response.data)

    def test_generate_endpoint_validates_and_returns_json(self) -> None:
        client = advanced_ai_application.app.test_client()
        invalid_response = client.post("/generate", json={"topic": 123})
        self.assertEqual(invalid_response.status_code, 400)

        with patch.object(
            advanced_ai_application,
            "run_pipeline",
            return_value="generated package",
        ) as run_pipeline:
            response = client.post(
                "/generate",
                json={"topic": " Kenyan agriculture "},
            )

        run_pipeline.assert_called_once_with("Kenyan agriculture")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "topic": "Kenyan agriculture",
                "content_package": "generated package",
            },
        )

    def test_format_output_requests_the_complete_content_package(self) -> None:
        with patch.object(
            advanced_ai_application,
            "_generate",
            return_value="generated package",
        ) as generate:
            result = advanced_ai_application.format_output("five key points")

        self.assertEqual(result, "generated package")
        prompt = generate.call_args.args[0]
        self.assertIn("Blog post", prompt)
        self.assertIn("exactly 5 distinct", prompt)
        self.assertIn("LinkedIn post: exactly 1", prompt)
        self.assertIn("Facebook post: exactly 1", prompt)
        self.assertIn("five key points", prompt)

    def test_pipeline_saves_generated_content_to_text_file(self) -> None:
        package = "complete content package"
        with tempfile.TemporaryDirectory() as output_dir:
            output_path = Path(output_dir) / "content_package.txt"
            with (
                patch.object(
                    advanced_ai_application,
                    "__file__",
                    str(Path(output_dir) / "pipeline.py"),
                ),
                patch.object(
                    advanced_ai_application,
                    "research",
                    return_value="research",
                ),
                patch.object(
                    advanced_ai_application,
                    "summarize",
                    return_value="summary",
                ),
                patch.object(
                    advanced_ai_application,
                    "format_output",
                    return_value=package,
                ),
            ):
                result = advanced_ai_application.run_pipeline("test topic")

            self.assertEqual(result, package)
            self.assertEqual(output_path.read_text(encoding="utf-8"), package + "\n")


if __name__ == "__main__":
    unittest.main()
