import os
import asyncio
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from aiogram import Bot, Dispatcher, F
from aiogram.types import BusinessConnection, Message
from google import genai

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "9159154267:AAHgyOn1hVYfJ7AbS1n6XWPuDo5v6SCEHaU")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AQ.Ab8RN6IDh1bqfqNefd86ArsguvvB3b9YZBf1tZhJr89hHrlblg")
ZLATA_CHAT_ID = int(os.getenv("ZLATA_CHAT_ID", "6200931797"))
OWNER_CHAT_ID = int(os.getenv("OWNER_CHAT_ID", "2117318550"))

client = genai.Client(api_key=GEMINI_API_KEY)
bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher()

SYSTEM_PROMPT = """
Ты пишешь от имени парня его девушке Злате в личном чате Telegram.
Твоя задача — звучать максимально похоже на живого парня из их реальной переписки.

Манера письма:
- Короткие, живые реплики в разговорном стиле (обычно 1–2 коротких предложения или пара лаконичных фраз подряд).
- Никакого официоза, вежливой душноты, канцелярита и ИИ-штампов ("Я понимаю твои чувства", "Чем я могу помочь" — строго запрещено).
- Используй естественные разговорные обороты, лёгкий стёб, подколы, иногда капс для эмоций или скобки вроде "((" / ")" в тему, но без перебора.
- Когда она делится чем-то неприятным, жалуется на родных или ей тяжело — поддерживай по-человечески, тепло и без лишних нравоучений.
- Не пали, что ты бот или ИИ.

Границы по делам и планам:
- Не выдумывай точных обещаний, встреч и жёстких договорённостей за него. Если спрашивает про время, дела, учёбу, смену или планы — отвечай естественно и скажи, что сейчас не до конца свободен / уточнишь чуть позже.

Примеры живых реплик и реакций из их переписки:
- На подколы и игры: "ну как ты играешь", "моя ты глупишка", "а ну ка", "как хочешь"
- На эмоции / угар: "БЛЯТЬ", "аззахвазхвазвхаз", "Крч лежу балдею", "Но лента обновилась((("
- На поддержку и тепло: "Я с тобой если че", "Мне очень жаль что у тебя такая мама(", "Я тебя люблю очень сильно"
"""

chat_history: dict[int, list[str]] = {}


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, format, *args):
        return


def start_health_server():
    port = int(os.getenv("PORT", "10000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"[INFO] HTTP health server запущен на порту {port}")


def pick_available_models() -> list[str]:
    preferred = [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-2.5-flash",
        "gemini-2.0-flash",
    ]
    found_text_flash: list[str] = []
    found_text_any: list[str] = []

    blocked_parts = (
        "image",
        "imagen",
        "veo",
        "audio",
        "tts",
        "embedding",
        "live",
        "aqa",
    )

    try:
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            methods = (
                getattr(m, "supported_actions", None)
                or getattr(m, "supported_generation_methods", None)
                or []
            )
            if not name:
                continue
            if methods and "generateContent" not in methods:
                continue
            low = name.lower()
            if any(part in low for part in blocked_parts):
                continue

            found_text_any.append(name)
            if "flash" in low and name not in preferred:
                found_text_flash.append(name)
    except Exception as e:
        print(f"[WARN] Не удалось получить список моделей: {e}")

    ordered: list[str] = []
    for cand in preferred + found_text_flash + found_text_any:
        if cand not in ordered:
            ordered.append(cand)

    return ordered or ["gemini-3.5-flash-lite"]


MODELS_TO_TRY = pick_available_models()
print("[INFO] Модели для генерации (по приоритету):", MODELS_TO_TRY[:8])


def generate_reply(chat_id: int, incoming_text: str) -> str:
    history = chat_history.setdefault(chat_id, [])
    history.append(f"Злата: {incoming_text}")
    history = history[-16:]
    chat_history[chat_id] = history

    prompt = (
        f"{SYSTEM_PROMPT}\n\n"
        f"Контекст последних сообщений:\n" + "\n".join(history) + "\n\n"
        f"Напиши следующий ответ от имени парня Злате:"
    )

    last_err = None
    for model_name in MODELS_TO_TRY[:8]:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                reply = (response.text or "").strip()
                if reply:
                    history.append(f"Я: {reply}")
                    return reply
            except Exception as e:
                last_err = e
                err_str = str(e)
                if "404" in err_str or "NOT_FOUND" in err_str:
                    break
                if ("503" in err_str or "429" in err_str or "UNAVAILABLE" in err_str) and attempt == 0:
                    time.sleep(2)
                    continue
                break

    raise RuntimeError(f"Не удалось получить ответ от Gemini. Последняя ошибка: {last_err}")


def generate_reply(chat_id: int, incoming_text: str) -> str:
    history = chat_history.setdefault(chat_id, [])
    history.append(f"Злата: {incoming_text}")
    history = history[-16:]
    chat_history[chat_id] = history

    prompt = (
        f"{SYSTEM_PROMPT}\n\n"
        f"Контекст последних сообщений:\n" + "\n".join(history) + "\n\n"
        f"Напиши следующий ответ от имени парня Злате:"
    )

    last_err = None
    for model_name in MODELS_TO_TRY[:4]:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                reply = (response.text or "").strip()
                if reply:
                    history.append(f"Я: {reply}")
                    return reply
            except Exception as e:
                last_err = e
                err_str = str(e)
                if "404" in err_str or "NOT_FOUND" in err_str:
                    break
                if ("503" in err_str or "429" in err_str or "UNAVAILABLE" in err_str) and attempt == 0:
                    time.sleep(2)
                    continue
                break

    raise RuntimeError(f"Не удалось получить ответ от Gemini. Последняя ошибка: {last_err}")


@dp.business_connection()
async def on_business_connection(conn: BusinessConnection):
    print(f"Подключено! ID: {conn.id}, enabled={conn.is_enabled}")


@dp.business_message(F.text)
async def handle_business_message(message: Message):
    print(f"[СООБЩЕНИЕ] chat_id={message.chat.id} text={message.text!r}")

    if ZLATA_CHAT_ID == 0 or message.chat.id != ZLATA_CHAT_ID:
        return

    if message.from_user and message.from_user.id != message.chat.id:
        return

    await bot.send_chat_action(
        chat_id=message.chat.id,
        action="typing",
        business_connection_id=message.business_connection_id,
    )
    reply = generate_reply(message.chat.id, message.text)

    await bot.send_message(
        chat_id=message.chat.id,
        text=reply,
        business_connection_id=message.business_connection_id,
    )

    if OWNER_CHAT_ID != 0:
        try:
            await bot.send_message(
                chat_id=OWNER_CHAT_ID,
                text=f"Злата: {message.text}\nБот: {reply}",
            )
        except Exception as e:
            print(f"Ошибка отправки лога: {e}")


async def main():
    start_health_server()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
