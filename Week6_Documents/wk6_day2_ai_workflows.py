'''
Multi-Step AI Workflows
Design a three-step workflow: research, summarize, format.

STEP A
research(topic)
Calls OpenAI or searches for facts
→
STEP B
summarize(raw_text)
Condenses into key points
→
STEP C
format_output(summary)
Turns it into the final product
'''

import os
import logging
from collections.abc import Callable


logger = logging.getLogger(__name__)


def _generate_with_anthropic(api_key: str, prompt: str) -> str:
    import anthropic

    response = anthropic.Anthropic(api_key=api_key).messages.create(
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
        raise RuntimeError(
            "No AI API key is configured ANTHROPIC_API_KEY,."
        )

    failures = []
    for name, api_key, generate in configured:
        try:
            return generate(api_key, prompt)
        except Exception as exc:
            logger.warning(
                "%s request failed; trying the next configured provider: %s",
                name,
                exc,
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


def run_pipeline(topic: str) -> str:
    """Run research, summarization, and formatting in sequence."""
    logger.info("Pipeline started: %s", topic)

    try:
        print(f"[1/3] Researching: {topic}")
        raw = research(topic)
    except Exception as exc:
        logger.error(
            "Pipeline failed at step='research', input=%r: %s",
            topic,
            exc,
        )
        return "Pipeline failed. Check automation.log for details."

    try:
        print("[2/3] Summarizing...")
        summary = summarize(raw)
    except Exception as exc:
        logger.error(
            "Pipeline failed at step='summarize', input=%r: %s",
            raw,
            exc,
        )
        return "Pipeline failed. Check automation.log for details."

    try:
        print("[3/3] Formatting output...")
        final = format_output(summary)
        logger.info("Pipeline completed OK")
        return final
    except Exception as exc:
        logger.error(
            "Pipeline failed at step='format_output', input=%r: %s",
            summary,
            exc,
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
    result = run_pipeline("Talk about Water business in ukambani and recomend town to setup one")
    print(result)
