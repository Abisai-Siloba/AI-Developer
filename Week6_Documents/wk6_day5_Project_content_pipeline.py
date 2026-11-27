"""
Content pipeline: Research by topic or description.
Three-step workflow: research, summarize, format.
Content package: blog post + 5 tweets + 1 LinkedIn post + 1 Facebook post.
"""

import logging
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template_string, request

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("automation.log", encoding="utf-8"),
    ],
)

logger = logging.getLogger(__name__)
app = Flask(__name__)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Content Pipeline</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background-color: #f4f6f8;
            color: #1f2937;
            max-width: 800px;
            margin: 40px auto;
            padding: 0 20px;
            line-height: 1.6;
        }
        .card {
            background: #ffffff;
            padding: 28px;
            border-radius: 12px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
        }
        h1 {
            margin-top: 0;
            font-size: 1.6rem;
            color: #111827;
        }
        p.subtitle {
            color: #6b7280;
            margin-top: -8px;
            margin-bottom: 24px;
            font-size: 0.95rem;
        }
        form {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
        }
        input[type="text"] {
            flex: 1;
            min-width: 240px;
            padding: 12px 14px;
            border: 1px solid #d1d5db;
            border-radius: 8px;
            font-size: 1rem;
        }
        button {
            background-color: #2563eb;
            color: white;
            border: none;
            padding: 12px 22px;
            border-radius: 8px;
            font-size: 1rem;
            font-weight: 600;
            cursor: pointer;
        }
        button:hover {
            background-color: #1d4ed8;
        }
        button:disabled {
            background-color: #93c5fd;
            cursor: not-allowed;
        }
        #loading {
            display: none;
            margin-top: 18px;
            color: #2563eb;
            font-weight: 500;
        }
        .error {
            margin-top: 20px;
            padding: 14px;
            background-color: #fee2e2;
            color: #991b1b;
            border-radius: 8px;
        }
        .output-box {
            margin-top: 24px;
            padding: 20px;
            background-color: #f9fafb;
            border: 1px solid #e5e7eb;
            border-radius: 8px;
            white-space: pre-wrap;
            font-size: 0.95rem;
        }
        .output-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-top: 24px;
            margin-bottom: -14px;
        }
        .copy-btn {
            background-color: #e5e7eb;
            color: #374151;
            padding: 6px 12px;
            font-size: 0.85rem;
        }
        .copy-btn:hover {
            background-color: #d1d5db;
        }
    </style>
</head>
<body>
    <div class="card">
        <h1>Business content Generator Pipeline</h1>
        <p class="subtitle">Enter a topic to generate a blog post, 5 tweets, 1 LinkedIn post, and 1 Facebook post.</p>
        
        <form method="POST" action="/" onsubmit="showLoading()">
            <input type="text" name="topic" placeholder="e.g., Remote work productivity trends" value="{{ topic }}" required>
            <button type="submit" id="submitBtn">Generate Content</button>
        </form>

        <div id="loading">Running 3-step pipeline (Researching → Summarizing → Formatting)... This may take 15–30 seconds.</div>

        {% if error %}
            <div class="error">{{ error }}</div>
        {% endif %}

        {% if result %}
            <div class="output-header">
                <strong>Generated Content Package</strong>
                <button type="button" class="copy-btn" onclick="copyOutput()">Copy Text</button>
            </div>
            <div class="output-box" id="outputText">{{ result }}</div>
        {% endif %}
    </div>

    <script>
        function showLoading() {
            document.getElementById("submitBtn").disabled = true;
            document.getElementById("submitBtn").innerText = "Generating...";
            document.getElementById("loading").style.display = "block";
        }
        function copyOutput() {
            const text = document.getElementById("outputText").innerText;
            navigator.clipboard.writeText(text);
            alert("Content package copied to clipboard!");
        }
    </script>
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
    """Calls AI to gather background information on the topic."""
    return _generate(
        f"Research this topic thoroughly for a general business audience: {topic}"
    )


def summarize(raw_text: str) -> str:
    """Condenses raw research into 5 key points."""
    return _generate(f"Summarize into exactly 5 bullet points: {raw_text}")


def format_output(summary: str) -> str:
    """Create a blog post and matching social content package."""
    return _generate(
        "Create a complete content package using the key points below. "
        "Return exactly these sections in this order:\n"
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
    error = None

    if request.method == "POST":
        topic = request.form.get("topic", "").strip()
        if not topic:
            error = "Please enter a topic."
        else:
            result = run_pipeline(topic)
            if (
                result.startswith("Pipeline failed")
                or result.startswith("Invalid input")
                or result.startswith("Pipeline output could not be saved")
            ):
                error = result
                result = None

    return render_template_string(
        HTML_TEMPLATE,
        topic=topic,
        result=result,
        error=error,
    )


@app.route("/generate", methods=["GET", "POST"])
def generate_endpoint():
    data = request.get_json(silent=True)
    topic = data.get("topic") if isinstance(data, dict) else None
    if topic is None:
        topic = request.args.get("topic", "")
    if not isinstance(topic, str) or not topic.strip():
        return jsonify({"error": "Missing or invalid 'topic' parameter."}), 400

    topic = topic.strip()
    result = run_pipeline(topic)
    if (
        result.startswith("Pipeline failed")
        or result.startswith("Invalid input")
        or result.startswith("Pipeline output could not be saved")
    ):
        return jsonify({"error": result}), 500
    return jsonify({"topic": topic, "content_package": result})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)