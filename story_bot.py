"""
StoryBot — Telethon → Multi-Provider Vision → Storyteller

Flow:
  1. ESP32 takes a photo and sends it to a Telegram bot
  2. Telethon intercepts the photo
  3. Passes it to the vision provider pipeline (Gemini → Groq → OpenRouter)
  4. The model generates the next paragraph of the story
  5. Everything is saved to story.json
"""

import asyncio
import base64
import json
import logging
import os
import requests
from datetime import datetime, timezone
from pathlib import Path
from telethon import TelegramClient, events

# Load .env if present
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip())

BASE_DIR = Path(__file__).parent
STORY_FILE = BASE_DIR / "story.json"
SESSION_FILE = str(BASE_DIR / "story_bot_session")

API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
USER_CHAT_ID = int(os.environ["TELEGRAM_USER_CHAT_ID"])

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.2-11b-vision-preview")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-lite-preview-02-05")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

PROMPT = (
    "You are the person living this story. Every time you receive a photo, "
    "describe in FIRST PERSON what you see and feel, as if it were your personal diary. "
    "Use a disillusioned, melancholic style inspired by Mark Fisher: clinical observation "
    "of the everyday, a sense of loss, the dull repetition of days, the emptiness beneath "
    "the surface of things. Every detail is a reminder of what could have been and was not. "
    "Observe the details in the image to infer the time of day and use it naturally when it fits. "
    "Build a coherent context based on what you see: domestic spaces, the sea, the city, nature. "
    "If there is previous context (the story so far), integrate it and continue naturally, "
    "as a continuous narrative, WITHOUT chapter numbers. "
    "Write 80-150 words. No commentary, only the narration."
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger(__name__)


def load_story() -> list[str]:
    if STORY_FILE.exists():
        return json.loads(STORY_FILE.read_text())
    return []


def save_story(paragraphs: list[str]) -> None:
    STORY_FILE.write_text(json.dumps(paragraphs, indent=2, ensure_ascii=False))


def get_mime(data: bytes) -> str:
    if data[:3] == b'\xff\xd8\xff':
        return "image/jpeg"
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return "image/png"
    return "image/jpeg"


def describe_with_gemini(data: bytes) -> str | None:
    mime = get_mime(data)
    img_b64 = base64.b64encode(data).decode()
    story = load_story()
    context = "\n\n".join(story) if story else "No previous context."
    payload = {
        "contents": [{
            "parts": [
                {"text": f"{PROMPT}\n\nStory so far:\n{context}"},
                {"inline_data": {"mime_type": mime, "data": img_b64}}
            ]
        }],
        "generationConfig": {"maxOutputTokens": 400}
    }
    try:
        resp = requests.post(GEMINI_URL, json=payload, timeout=60)
        if not resp.ok:
            log.warning(f"Gemini error {resp.status_code}")
            return None
        candidates = resp.json().get("candidates", [])
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()
    except Exception as e:
        log.warning(f"Gemini exception: {e}")
        return None


def describe_with_groq(data: bytes) -> str | None:
    if not GROQ_API_KEY:
        return None
    mime = get_mime(data)
    img_b64 = base64.b64encode(data).decode()
    story = load_story()
    context = "\n\n".join(story) if story else "No previous context."
    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": f"Story so far:\n{context}"},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_b64}"}}
            ]}
        ],
        "max_tokens": 400
    }
    try:
        resp = requests.post(GROQ_URL, json=payload,
                             headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                             timeout=60)
        if not resp.ok:
            log.warning(f"Groq error {resp.status_code}")
            return None
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        log.warning(f"Groq exception: {e}")
        return None


def describe_with_openrouter(data: bytes) -> str | None:
    if not OPENROUTER_API_KEY:
        return None
    mime = get_mime(data)
    img_b64 = base64.b64encode(data).decode()
    story = load_story()
    context = "\n\n".join(story) if story else "No previous context."
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": f"Story so far:\n{context}"},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_b64}"}}
            ]}
        ],
        "max_tokens": 400
    }
    try:
        resp = requests.post(OPENROUTER_URL, json=payload,
                             headers={
                                 "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                                 "HTTP-Referer": "https://github.com/obscura"
                             },
                             timeout=60)
        if not resp.ok:
            log.warning(f"OpenRouter error {resp.status_code}")
            return None
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        log.warning(f"OpenRouter exception: {e}")
        return None


def describe_image(data: bytes) -> str | None:
    for attempt, provider in enumerate([
        ("Gemini", describe_with_gemini),
        ("Groq", describe_with_groq),
        ("OpenRouter", describe_with_openrouter),
    ]):
        name, fn = provider
        log.info(f"Attempt {attempt + 1}: {name}")
        result = fn(data)
        if result:
            log.info(f"OK: {name}")
            return result
        log.warning(f"Failed: {name}")
    return None


client = TelegramClient(SESSION_FILE, API_ID, API_HASH)


@client.on(events.NewMessage)
async def handle_photo(event):
    if not event.photo:
        return
    if event.message.message:
        return

    age = (datetime.now(timezone.utc) - event.message.date).total_seconds()
    if age > 60:
        return

    log.info("Photo received")
    try:
        raw = await event.download_media(bytes)
        description = describe_image(raw)
        if not description:
            log.warning("All providers failed")
            return

        paragraphs = load_story()
        paragraphs.append(description)
        save_story(paragraphs)

        log.info(f"Paragraph {len(paragraphs)}: {description[:80]}...")

        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": USER_CHAT_ID,
            "text": f"{description}",
            "parse_mode": "Markdown"
        }
        resp = requests.post(url, json=payload, timeout=10)
        if not resp.ok:
            log.error(f"Telegram error {resp.status_code}: {resp.text}")
        else:
            log.info("Story sent to Telegram")

    except Exception as e:
        log.error(f"Error: {e}")


async def main():
    await client.start(bot_token=BOT_TOKEN)
    paragraphs = load_story()
    log.info(f"StoryBot active — {len(paragraphs)} paragraphs saved")
    log.info("Provider pipeline: Gemini (primary) → Groq → OpenRouter")
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
