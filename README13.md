# Multi-Step AI Workflow

This script runs a three-step pipeline for a topic: research for a Kenyan
business audience, summarize the research into five points, then format those
points as a two-paragraph campaign brief. Progress and the final brief appear
in the terminal; detailed logs are written to `automation.log`.

## Setup and run

From the repository root, install the packages and add your Anthropic key to
the root `.env` file:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install openai anthropic python-dotenv
```

```text
ANTHROPIC_API_KEY=your_anthropic_api_key
```

Run the workflow with:

```powershell
.\.venv\Scripts\python.exe .\Week6_Documents\wk6_day2_ai_workflows.py
```

Anthropic is the only enabled provider in the current script. Keep API keys
private, and do not send sensitive information to an AI provider unless
authorized.