import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


SCRIPT_PATH = Path(__file__).with_name("wk6_day4_Testing_and_Reliability.py")
SPEC = importlib.util.spec_from_file_location("testing_and_reliability", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load script from {SCRIPT_PATH}")
testing_and_reliability = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(testing_and_reliability)


class TestingAndReliabilityTests(unittest.TestCase):
    def test_normal_input_runs_all_pipeline_steps(self) -> None:
        with (
            patch.object(testing_and_reliability, "research", return_value="research"),
            patch.object(testing_and_reliability, "summarize", return_value="summary"),
            patch.object(
                testing_and_reliability, "format_output", return_value="final brief"
            ),
        ):
            result = testing_and_reliability.run_pipeline("Market research")

        self.assertEqual(result, "final brief")

    def test_empty_input_returns_guidance_and_logs_input(self) -> None:
        with (
            self.assertLogs(testing_and_reliability.logger, level="ERROR") as captured,
            patch.object(testing_and_reliability, "research") as research,
        ):
            result = testing_and_reliability.run_pipeline("   ")

        self.assertEqual(
            result,
            "Please provide a topic before starting the pipeline.",
        )
        self.assertIn("input='   '", captured.output[0])
        self.assertRegex(captured.output[0], r"\d{4}-\d{2}-\d{2}T")
        research.assert_not_called()

    def test_invalid_input_returns_guidance_and_logs_input(self) -> None:
        with (
            self.assertLogs(testing_and_reliability.logger, level="ERROR") as captured,
            patch.object(testing_and_reliability, "research") as research,
        ):
            result = testing_and_reliability.run_pipeline(None)

        self.assertEqual(result, "Invalid input: topic must be text.")
        self.assertIn("input=None", captured.output[0])
        self.assertRegex(captured.output[0], r"\d{4}-\d{2}-\d{2}T")
        research.assert_not_called()

    def test_api_client_uses_timeout_and_sdk_retries(self) -> None:
        messages = SimpleNamespace(
            create=Mock(
                return_value=SimpleNamespace(
                    content=[SimpleNamespace(type="text", text="answer")]
                )
            )
        )
        anthropic_client = Mock(return_value=SimpleNamespace(messages=messages))
        anthropic_module = SimpleNamespace(Anthropic=anthropic_client)

        with patch.dict(sys.modules, {"anthropic": anthropic_module}):
            result = testing_and_reliability._generate_with_anthropic("key", "prompt")

        self.assertEqual(result, "answer")
        anthropic_client.assert_called_once_with(
            api_key="key",
            timeout=30.0,
            max_retries=3,
        )


if __name__ == "__main__":
    unittest.main()
