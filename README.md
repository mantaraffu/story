# Obscura StoryBot

ESP32 → Telegram → Vision AI → First-person narrative.

## Flow

1. **ESP32** takes a photo and sends it to a Telegram bot
2. **Telethon** intercepts the photo in real time
3. **Vision pipeline** (Gemini → Groq → OpenRouter) analyzes the image
4. **LLM** generates the next paragraph of the story in first person, Mark Fisher style
5. **story.json** is updated with the new paragraph
6. **Telegram** receives the story

## Style

- First-person diary entry
- Disillusioned, melancholic, inspired by Mark Fisher
- Time of day emerges naturally from the scene (light, shadows, context)
- Continuous narrative, no chapter numbers

## Requirements

- Python 3.12+
- `telethon`
- `requests`

## Setup

```bash
# Create a virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install telethon requests

# Copy and fill in the environment file
cp .env.example .env
# edit .env with your API keys
```

Then run:

```bash
python story_bot.py
```

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `TELEGRAM_API_ID` | Yes | Telegram API ID |
| `TELEGRAM_API_HASH` | Yes | Telegram API hash |
| `TELEGRAM_BOT_TOKEN` | Yes | Telegram bot token |
| `TELEGRAM_USER_CHAT_ID` | Yes | Destination chat ID |
| `GEMINI_API_KEY` | Yes | Gemini API key (primary provider) |
| `GROQ_API_KEY` | No | Groq API key (fallback) |
| `OPENROUTER_API_KEY` | No | OpenRouter API key (fallback) |
| `GEMINI_MODEL` | No | Gemini model name (default: gemini-2.5-flash-lite) |
| `GROQ_MODEL` | No | Groq model name (default: llama-3.2-11b-vision-preview) |
| `OPENROUTER_MODEL` | No | OpenRouter model name (default: google/gemini-2.0-flash-lite-preview-02-05) |

## Project Structure

```
story/
├── README.md
├── .env.example
├── story_bot.py           # Main bot
├── story.json             # Collected paragraphs
└── story_bot_session.session  # Telethon session (generated)
```
