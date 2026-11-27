"""
Testing and Reliability
Design a three-step workflow: research, summarize, format.
"""

import os
import logging
from collections.abc import Callable
from datetime import datetime


logger = logging.getLogger(__name__)


def _log_error(message: str, input_value: object) -> None:
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    logger.error("%s | input=%r | %s", timestamp, input_value, message)


def _generate_with_anthropic(api_key: str, prompt: str) -> str:
    import anthropic

    client = anthropic.Anthropic(
        api_key=api_key,
        timeout=30.0,
        max_retries=3,
    )
    response = client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5"),
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    text = "\n".join(
        block.text
        for block in response.content
        if getattr(block, "type", None) == "text"
    )
    if not text:
        raise RuntimeError("Anthropic returned an empty response.")
    return text


def _generate(prompt: str) -> str:
    providers: tuple[tuple[str, str, Callable[[str, str], str]], ...] = (       
        ("Anthropic", "ANTHROPIC_API_KEY", _generate_with_anthropic),       
    )

    configured = []
    for name, key, generate in providers:
        api_key = os.getenv(key)
        if api_key:
            configured.append((name, api_key, generate))
    if not configured:
        error = RuntimeError(
            "No AI API key is configured (ANTHROPIC_API_KEY)."
        )
        _log_error(str(error), prompt)
        raise error

    failures = []
    for name, api_key, generate in configured:
        try:
            return generate(api_key, prompt)
        except Exception as exc:
            _log_error(
                f"{name} request failed; trying the next configured provider: "
                f"{exc}",
                prompt,
            )
            failures.append(f"{name}: {exc}")

    raise RuntimeError("Configured AI providers failed. " + " | ".join(failures))


def research(topic: str) -> str:
    """Calls AI to gather backgrounds on the topic."""
    return _generate(
        f"Research this topic for a Kenyan business audience: {topic}"
    )


def summarize(raw_text: str) -> str:
    """Condenses raw research into 5 key points."""
    return _generate(f"Summarize into exactly 5 bullet points: {raw_text}")


def format_output(summary: str) -> str:
    """Formats the summary into a professional campaign brief."""
    return _generate(
        f"Turn these points into a two-paragraph marketing brief: {summary}"
    )


def run_pipeline(topic: object) -> str:
    """Run research, summarization, and formatting in sequence."""
    if not isinstance(topic, str):
        _log_error("Pipeline input must be a string.", topic)
        return "Invalid input: topic must be text."
    if not topic.strip():
        _log_error("Pipeline input is empty.", topic)
        return "Please provide a topic before starting the pipeline."

    logger.info("Pipeline started: %s", topic)

    try:
        print(f"[1/3] Researching: {topic}")
        raw = research(topic)
    except Exception as exc:
        _log_error(
            f"Pipeline failed at step='research': {exc}",
            topic,
        )
        return "Pipeline failed. Check automation.log for details."

    try:
        print("[2/3] Summarizing...")
        summary = summarize(raw)
    except Exception as exc:
        _log_error(
            f"Pipeline failed at step='summarize': {exc}",
            raw,
        )
        return "Pipeline failed. Check automation.log for details."

    try:
        print("[3/3] Formatting output...")
        final = format_output(summary)
        logger.info("Pipeline completed OK")
        return final
    except Exception as exc:
        _log_error(
            f"Pipeline failed at step='format_output': {exc}",
            summary,
        )
        return "Pipeline failed. Check automation.log for details."


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(message)s",
        handlers=[
            logging.FileHandler("automation.log", encoding="utf-8"),
        ],
    )
    result = run_pipeline("which county produces more foods")
    print(result)
