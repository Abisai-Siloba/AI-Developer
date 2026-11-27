# AI Content Package Generator

## What it does

This Python application creates a content package for a topic through a
three-step AI workflow:

1. Researches the topic for a Kenyan business audience.
2. Summarizes the research into five key points.
3. Turns those points into a blog post, exactly five numbered tweets, one
   LinkedIn post, and one Facebook post.

The generated package is displayed in the web app and saved to
`Week6_Documents\content_package.txt`. Each successful run replaces the file
with the latest package. Review AI-generated research and content for accuracy
and suitability before publishing.

## Live web app

The deployed web app is ready to test: [Business Content Generator](https://business-content-generator.onrender.com).

## Setup cost and monthly maintenance

- One-time setup: **KSh 22,000**
- Monthly maintenance: **KSh 3,500**

Anthropic API usage is billed separately by the provider.

## Setup

1. Install Python 3.10 or later.
2. Open PowerShell in the repository folder and install the required packages:

   ```powershell
   python -m pip install anthropic python-dotenv Flask
   ```

3. Create a `.env` file in the repository folder and add your Anthropic API
   key:

   ```text
   ANTHROPIC_API_KEY=your_anthropic_api_key
   ```

   Keep the key private. The application uses the `claude-haiku-4-5` model by
   default. To choose another model available to your account, optionally add
   `ANTHROPIC_MODEL=your_model_name` to `.env`.

## Run

From the repository folder, run:

```powershell
python .\Week6_Documents\wk6_day5_Project_content_pipeline.py
```

The Flask web app starts locally. Open `http://127.0.0.1:10000` in a browser,
enter a topic, and select **Generate Content**. The generated content is shown
on the page and saved to `Week6_Documents\content_package.txt`; execution
details and errors are written to `automation.log`.