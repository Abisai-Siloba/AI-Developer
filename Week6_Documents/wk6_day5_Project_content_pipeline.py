"""
Content pipeline; Research by Topic or description
Three steps_workflow: research, summarize, format.
Content package: blog post + 5 tweets + 1 LinkedIn post + 1 Facebook post.
"""

import os
import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template_string, request


logger = logging.getLogger(__name__)

app = Flask(__name__)

WEB_FORM_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Content Pipeline</title>
    <style>
        * {
            box-sizing: border-box;
        }
        body {
            min-height: 100vh;
            margin: 0;
            padding: 24px;
            display: grid;
            place-items: center;
            font-family: Arial, sans-serif;
            font-weight: 700;
        }
        main {
            width: min(100%, 640px);
        }
        form {
            display: grid;
            gap: 12px;
        }
        textarea,
        button,
        pre {
            font: inherit;
        }
        textarea {
            min-height: 120px;
        }
        pre {
            white-space: pre-wrap;
            overflow-wrap: anywhere;
        }
    </style>
</head>
<body>
    <main>
        <h1>Business Content Generator</h1>
        <form method="post">
            <label for="topic">What is your content about?</label>
            <textarea id="topic" name="topic" required>{{ topic|e }}</textarea>
            <button type="submit">Search content</button>
        </form>
        {% if result is not none %}
        <section aria-labelledby="result-heading">
            <h2 id="result-heading">Content package</h2>
            <pre>{{ result|e }}</pre>
        </section>
        {% endif %}
    </main>
</body>
</html>
"""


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
        max_tokens=4096,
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
    """Create a blog post and matching social content package."""
    return _generate(
        "Create a complete content package for a Kenyan business audience "
        "using the key points below. Return exactly these sections in this "
        "order:\n"
        "1. Blog post: one complete, polished blog post with a title and body.\n"
        "2. Tweets: exactly 5 distinct, standalone tweets, numbered 1 to 5.\n"
        "3. LinkedIn post: exactly 1 professional LinkedIn post.\n"
        "4. Facebook post: exactly 1 engaging Facebook post.\n"
        "Do not omit, combine, or add deliverables. Keep each social post "
        "appropriate to its platform.\n\n"
        f"Key points:\n{summary}"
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
    except Exception as exc:
        _log_error(
            f"Pipeline failed at step='format_output': {exc}",
            summary,
        )
        return "Pipeline failed. Check automation.log for details."

    output_path = Path(__file__).with_name("content_package.txt")
    try:
        output_path.write_text(final + "\n", encoding="utf-8")
    except OSError as exc:
        _log_error(
            f"Pipeline failed at step='save_output': {exc}",
            output_path,
        )
        return "Pipeline output could not be saved. Check automation.log for details."

    logger.info("Pipeline completed OK; content package saved to %s", output_path)
    return final


@app.route("/", methods=["GET", "POST"])
def home():
    topic = ""
    result = None
    if request.method == "POST":
        topic = request.form.get("topic", "")
        result = run_pipeline(topic)
    return render_template_string(
        WEB_FORM_TEMPLATE,
        topic=topic,
        result=result,
    )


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
    app.run(debug=False)
