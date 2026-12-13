import json
import logging
import os
import re
import sqlite3
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

import requests
from gigachat import GigaChat
from gigachat.models import Chat, Messages, MessagesRole

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env(ENV_PATH)

DATA_DIR = Path(os.getenv("DATA_DIR", str(ROOT))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "replyly.db"
LOG_PATH = DATA_DIR / "bot.log"

TG_TOKEN = (os.getenv("TG_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
GC_CREDENTIALS = os.getenv("GIGACHAT_CREDENTIALS", "").strip()
GC_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS").strip()
GC_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat-2-Max").strip()

API = f"https://api.telegram.org/bot{TG_TOKEN}"
FILE_API = f"https://api.telegram.org/file/bot{TG_TOKEN}"

log = logging.getLogger("replyly")
log.setLevel(logging.INFO)


class SanitizedFormatter(logging.Formatter):
    def format(self, record):
        text = super().format(record)
        return text.replace(TG_TOKEN, "<TG_TOKEN>") if TG_TOKEN else text


_handler = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
_handler.setFormatter(SanitizedFormatter("%(asctime)s %(levelname)s %(message)s"))
log.addHandler(_handler)
_console = logging.StreamHandler()
_console.setFormatter(SanitizedFormatter("%(levelname)s %(message)s"))
log.addHandler(_console)

TONES = {
    "friendly": ("🟢 Дружеский", "тепло и по-дружески, без пафоса"),
    "flirt": ("😏 Флирт", "игриво, с лёгким флиртом, но без пошлости"),
    "confident": ("💪 Уверенный", "уверенно и прямо, без лишних извинений"),
    "humor": ("😄 С юмором", "с иронией и шуткой, но не грубо"),
    "calm": ("🌿 Спокойный", "мягко и спокойно, снимая напряжение"),
    "business": ("💼 Деловой", "по делу, вежливо и коротко, как в рабочей переписке"),
}

SYSTEM_PROMPT = (
    "Ты — Replyly, помощник по переписке в мессенджере. Тебе дают фрагмент переписки "
    "и просят подсказать, что ответить. Пиши по-русски, живо и естественно, как реальный "
    "человек в чате. Каждый вариант — 1–2 коротких предложения. Без пояснений, без кавычек, "
    "без markdown, без подписей вроде «Вариант 1». Не выдумывай факты, которых нет в переписке. "
    "Если контекста мало — отвечай нейтрально и уместно. "
    "Верни ровно три варианта ответа строго в формате:\n1. ...\n2. ...\n3. ..."
)

MAIN_KB = {
    "keyboard": [
        [{"text": "✍️ Подобрать ответ"}],
        [{"text": "🎭 Мой стиль"}, {"text": "🕘 История"}],
        [{"text": "ℹ️ Помощь"}],
    ],
    "resize_keyboard": True,
}

STATE = {}
LAST_REQUEST = {}


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                tg_id INTEGER PRIMARY KEY,
                name TEXT,
                style TEXT,
                tone TEXT DEFAULT 'friendly',
                created TEXT
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_id INTEGER,
                source TEXT,
                answer TEXT,
                created TEXT
            );
            """
        )


def get_user(tg_id: int) -> sqlite3.Row:
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO users (tg_id, created) VALUES (?, datetime('now'))", (tg_id,))
        return conn.execute("SELECT * FROM users WHERE tg_id = ?", (tg_id,)).fetchone()


def set_user_field(tg_id: int, field: str, value) -> None:
    if field not in {"name", "style", "tone"}:
        return
    with db() as conn:
        conn.execute(f"UPDATE users SET {field} = ? WHERE tg_id = ?", (value, tg_id))


def add_history(tg_id: int, source: str, answer: str) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO history (tg_id, source, answer, created) VALUES (?, ?, ?, datetime('now'))",
            (tg_id, source, answer),
        )
        return int(cur.lastrowid)


def get_history_item(item_id: int, tg_id: int):
    with dt() as conn:
        return conn.execute(
            "SELECT * FROM history WHERE id = ? AND tg_id = ?", (item_id, tg_id)
        ).fetchone()


def user_history(tg_id: int, limit: int = 5):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM history WHERE tg_id = ? ORDER BY id DESC LIMIT ?", (tg_id, limit)
        ).fetchall()


def tg(method: str, **params):
    if not TG_TOKEN:
        return {"ok": False, "description": "no token"}
    try:
        resp = requests.post(f"{API}/{method}", json=params, timeout=40)
        data = resp.json()
        if not data.get("ok"):
            log.warning("tg %s failed: %s", method, data.get("description"))
        return data
    except requests.exceptions.RequestException as exc:
        log.warning("tg %s: %s", method, type(exc).__name__)
        return {"ok": False, "description": str(exc)}
    except Exception:
        log.exception("tg %s error", method)
        return {"ok": False}


def send(chat_id: int, text: str, keyboard=None) -> dict:
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if keyboard:
        payload["reply_markup"] = keyboard
    return tg("sendMessage", **payload)


def edit(chat_id: int, message_id: int, text: str, keyboard=None) -> None:
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "disable_web_page_preview": True}
    if keyboard:
        payload["reply_markup"] = keyboard
    tg("editMessageText", **payload)


def answer_cb(callback_id: str, text: str = "") -> None:
    tg("answerCallbackQuery", callback_query_id=callback_id, text=text)


def tones_kb(current: str) -> dict:
    rows, row = [], []
    for key, (label, _) in TONES.items():
        mark = "✅ " if key == current else ""
        row.append({"text": mark + label, "callback_data": f"tone:{key}"})
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return {"inline_keyboard": rows}


def result_kb(item_id: int) -> dict:
    return {
        "inline_keyboard": [
            [{"text": "🔁 Ещё варианты", "callback_data": f"more:{item_id}"}],
            [{"text": "🎭 Сменить тон", "callback_data": "tones"}],
        ]
    }


def profile_line(user) -> str:
    tone_label = TONES.get(user["tone"] or "friendly", TONES["friendly"])[0]
    style = (user["style"] or "").strip()
    return f"Тон: {tone_label}" + (f"\nСтиль: {style}" if style else "\nСтиль: пока не задан")


def start_text(name: str) -> str:
    hello = f"Привет, {name}!" if name else "Привет!"
    return (
        f"{hello} Я Replyly — подсказываю, что ответить в переписке.\n\n"
        "Как пользоваться:\n"
        "1. Пришли текст переписки (можно скопировать из чата) или скриншот.\n"
        "2. Получишь три варианта ответа.\n"
        "3. Выбери тон: флирт, юмор, деловой и другие.\n\n"
        "Кнопка «🎭 Мой стиль» — бот запомнит, как ты обычно пишешь, и будет отвечать похоже."
    )


RA_ROOT = ROOT / "russian_trusted_root_ca.pem"
RA_ROOT_URL = "https://gu-st.ru/content/lending/russian_trusted_root_ca_pem.crt"


def ensure_russian_ca():
    if RA_ROOT.exists() and RA_ROOT.stat().st_size > 500:
        return RA_ROOT
    try:
        resp = requests.get(RA_ROOT_URL, timeout=25)
        if resp.status_code == 200 and len(resp.content) > 500:
            RA_ROOT.write_bytes(resp.content)
            return RA_ROOT
    except Exception:
        log.warning("не удалось скачать корневой сертификат Минцифры")
    return None


_client = None


def gc_client():
    global _client
    if not GC_CREDENTIALS:
        return None
    if _client is None:
        ca = ensure_russian_ca()
        _client = GigaChat(
            credentials=GC_CREDENTIALS,
            scope=GC_SCOPE,
            model=GC_MODEL,
            timeout=90,
            max_retries=1,
            ca_bundle_file=str(ca) if ca else None,
        )
    return _client


def build_prompt(source: str, tone: str, style: str) -> str:
    label, hint = TONES.get(tone, TONES["friendly"])
    parts = [f"Тон ответа: {label} — {hint}."]
    if style:
        parts.append(f"Мой стиль общения: {style}")
    parts.append("Переписка (последнее сообщение — то, на которое нужен ответ):\n" + source.strip())
    parts.append("Дай три разных варианта ответа на последнее сообщение.")
    return "\n\n".join(parts)


def parse_variants(text: str):
    found = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        match = re.match(r"^(?:\d+[\.\)]\s*|[-•—]\s*)(.+)$", line)
        if match:
            item = re.sub(r"^[-•—]\s*", "", match.group(1).strip())
            found.append(item)
    if len(found) < 3:
        for block in re.split(r"\n{2,}", text):
            block = block.strip()
            if block and block not in found:
                found.append(block)
    cleaned = []
    for item in found:
        item = item.strip().strip("\"«»").strip()
        if len(item) > 1 and item not in cleaned:
            cleaned.append(item)
    return cleaned[:3]


def ask_model(source: str, tone: str, style: str, image: bytes = None):
    client = gc_client()
    if client is None:
        return None, "no_key"
    prompt = build_prompt(source, tone, style)
    try:
        if image:
            uploaded = client.upload_file(("screen.jpg", image, "image/jpeg"), purpose="general")
            message = Messages(
                role=MessagesRole.USER,
                content=prompt + "\n\nНа изображении — скриншот переписки, прочитай её и ответь на последнее сообщение.",
                attachments=[uploaded.id_],
            )
        else:
            message = Messages(role=MessagesRole.USER, content=prompt)
        response = client.chat(
            Chat(
                messages=[Messages(role=MessagesRole.SYSTEM, content=SYSTEM_PROMPT), message],
                model=GC_MODEL,
                temperature=0.85,
                max_tokens=500,
            )
        )
        content = response.choices[0].message.content or ""
        variants = parse_variants(content)
        if not variants:
            return None, "empty"
        return variants, None
    except Exception as exc:
        log.exception("gigachat error")
        return None, str(exc)


def format_result(variants, tone: str) -> str:
    label = TONES.get(tone, TONES["friendly"])[0]
    icons = ["1️⃣", "2️⃣", "3️⃣"]
    body = "\n\n".join(f"{icons[i]} {v}" for i, v in enumerate(variants))
    return f"💬 Варианты ответа · {label}\n\n{body}\n\nСкопируй подходящий или нажми «Ещё варианты»."


def download_photo(file_id: str):
    info = tg("getFile", file_id=file_id)
    if not info.get("ok"):
        return None
    path = info["result"]["file_path"]
    try:
        resp = requests.get(f"{FILE_API}/{path}", timeout=60)
        if resp.status_code == 200:
            return resp.content
    except Exception:
        log.exception("photo download failed")
    return None


def cooldown(tg_id: int, seconds: float = 4.0) -> bool:
    now = time.time()
    last = LAST_REQUEST.get(tg_id, 0)
    if now - last < seconds:
        return False
    LAST_REQUEST[tg_id] = now
    return True


def reply_variants(chat_id: int, tg_id: int, source: str, image=None, tone=None) -> None:
    user = get_user(tg_id)
    tone = tone or user["tone"] or "friendly"
    style = user["style"] or ""
    tg("sendChatAction", chat_id=chat_id, action="typing")
    variants, error = ask_model(source, tone, style, image)
    if error == "no_key":
        send(
            chat_id,
            "Мозги ещё не подключены: в файле .env нужно вписать ключ GigaChat в строку "
            "GIGACHAT_CREDENTIALS и перезапустить бота.",
        )
        return
    if variants is None:
        send(chat_id, "Не получилось сгенерировать ответ. Попробуй ещё раз через минуту.")
        return
    item_id = add_history(tg_id, source or "[фото]", "\n".join(variants))
    send(chat_id, format_result(variants, tone), result_kb(item_id))


def handle_style_answer(chat_id: int, tg_id: int, text: str) -> bool:
    state = STATE.get(tg_id)
    if not state or state.get("mode") != "style":
        return False
    if text.strip().lower() in {"/cancel", "отмена"}:
        STATE.pop(tg_id, None)
        send(chat_id, "Ок, анкету закрыл. Пришли переписку — подскажу ответ.", MAIN_KB)
        return True
    state["answers"].append(text.strip())
    step = len(state["answers"])
    if step == 1:
        send(chat_id, "2/3. Какие словечки или фразы ты часто используешь? Если нет — напиши «нет».")
    elif step == 2:
        send(chat_id, "3/3. С кем чаще переписываешься: друзья, свидания, работа? Можно несколько.")
    else:
        style = " | ".join(state["answers"])
        set_user_field(tg_id, "style", style)
        STATE.pop(tg_id, None)
        send(chat_id, "Запомнил твой стиль. Теперь ответы будут ближе к тому, как пишешь ты.\n\n" + profile_line(get_user(tg_id)), MAIN_KB)
    return True


def handle_message(message: dict) -> None:
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    tg_id = message.get("from", {}).get("id")
    text = (message.get("text") or "").strip()
    if chat.get("type") != "private":
        if text.startswith("/start"):
            send(chat_id, "Я работаю в личных сообщениях — напиши мне в личку.")
        return
    name = message.get("from", {}).get("first_name") or ""
    set_user_field(tg_id, "name", name)

    if text in {"/start", "start", "✍️ Подобрать ответ"}:
        send(chat_id, start_text(name), MAIN_KB)
        return

    if text in {"/style", "🎭 Мой стиль"}:
        STATE[tg_id] = {"mode": "style", "answers": []}
        send(
            chat_id,
            "Настроим стиль. Ответь на три вопроса (в любой момент можно написать «отмена»).\n\n"
            "1/3. Как ты обычно пишешь? Например: коротко, с эмодзи, на «ты», развёрнуто.",
            {"remove_keyboard": True},
        )
        return

    if text in {"/history", "🕘 История"}:
        items = user_history(tg_id)
        if not items:
            send(chat_id, "Пока пусто. Пришли переписку — и здесь появятся последние ответы.", MAIN_KB)
            return
        blocks = []
        for item in items:
            first = item["answer"].splitlines()[0]
            blocks.append(f"#{item['id']} · {item['created']}\n{first}")
        send(chat_id, "Последние подборки:\n\n" + "\n\n".join(blocks), MAIN_KB)
        return

    if text in {"/help", "ℹ️ Помощь"}:
        send(
            chat_id,
            "Как это работает:\n"
            "• Пришли текст переписки или скриншот — получишь три варианта ответа.\n"
            "• «🎭 Мой стиль» — бот запомнит манеру речи.\n"
            "• «🕘 История» — последние подборки.\n"
            "• Тон меняется кнопкой под ответом.\n\n"
            "Команды: /start, /style, /history, /help",
            MAIN_KB,
        )
        return

    if text in {"/tone", "🎭 Тон"}:
        user = get_user(tg_id)
        send(chat_id, "Выбери тон ответов:", tones_kb(user["tone"] or "friendly"))
        return

    if handle_style_answer(chat_id, tg_id, text):
        return

    photo = message.get("photo")
    if photo:
        if not cooldown(tg_id):
            send(chat_id, "Секунду, ещё обрабатываю предыдущий запрос.")
            return
        data = download_photo(photo[-1]["file_id"])
        if not data:
            send(chat_id, "Не смог скачать фото. Попробуй отправить ещё раз или пришли текст переписки.")
            return
        reply_variants(chat_id, tg_id, text or "[скриншот переписки]", image=data)
        return

    if text and not text.startswith("/"):
        if not cooldown(tg_id):
            send(chat_id, "Секунду, ещё обрабатываю предыдущий запрос.")
            return
        reply_variants(chat_id, tg_id, text)


def handle_callback(callback: dict) -> None:
    data = callback.get("data") or ""
    message = callback.get("message") or {}
    chat_id = message.get("chat", {}).get("id")
    message_id = message.get("message_id")
    tg_id = callback.get("from", {}).get("id")
    answer_cb(callback.get("id"))

    if data.startswith("tone:"):
        tone = data.split(":", 1)[1]
        if tone in TONES:
            set_user_field(tg_id, "tone", tone)
            edit(chat_id, message_id, "Тон сохранён: " + TONES[tone][0] + "\n\nПришли переписку — подскажу ответ в этом тоне.", tones_kb(tone))
        return

    if data == "tones":
        user = get_user(tg_id)
        send(chat_id, "Выбери тон ответов:", tones_kb(user["tone"] or "friendly"))
        return

    if data.startswith("more:"):
        item_id = int(data.split(":", 1)[1])
        item = get_history_item(item_id, tg_id)
        if not item:
            send(chat_id, "Не нашёл эту подборку. Пришли переписку заново.")
            return
        if not cooldown(tg_id):
            answer_cb(callback.get("id"), "Подожди пару секунд")
            return
        reply_variants(chat_id, tg_id, item["source"])


def handle_update(update: dict) -> None:
    try:
        if "message" in update:
            handle_message(update["message"])
        elif "callback_query" in update:
            handle_callback(update["callback_query"])
    except Exception:
        log.exception("update handling failed")


def set_commands() -> None:
    commands = [
        {"command": "start", "description": "Начать"},
        {"command": "style", "description": "Настроить мой стиль"},
        {"command": "tone", "description": "Выбрать тон ответов"},
        {"command": "history", "description": "Последние подборки"},
        {"command": "help", "description": "Как пользоваться"},
    ]
    tg("setMyCommands", commands=commands)


def main() -> None:
    if not TG_TOKEN:
        print("В .env не указан TG_TOKEN")
        return
    init_db()
    set_commands()
    me = tg("getMe")
    if not me.get("ok"):
        print("Нет связи с api.telegram.org — бот не сможет принимать сообщения.")
        print("Ответ Telegram:", str(me.get("description")).replace(TG_TOKEN, "<token>")[:200])
        return
    print(f"Бот запущен: @{me['result']['username']}")
    print("GigaChat:", "подключён" if GC_CREDENTIALS else "ключ не задан")
    offset = 0
    while True:
        try:
            resp = requests.get(
                f"{API}/getUpdates",
                params={"offset": offset, "timeout": 30, "allowed_updates": json.dumps(["message", "callback_query"])},
                timeout=45,
            )
            payload = resp.json()
            if not payload.get("ok"):
                log.warning("getUpdates: %s", payload.get("description"))
                time.sleep(3)
                continue
            for update in payload.get("result", []):
                offset = update["update_id"] + 1
                handle_update(update)
        except requests.exceptions.ReadTimeout:
            continue
        except requests.exceptions.ConnectionError:
            log.warning("нет соединения с Telegram, повтор через 5 секунд")
            time.sleep(5)
        except KeyboardInterrupt:
            print("Остановлено")
            return
        except Exception:
            log.exception("polling error")
            time.sleep(3)


if __name__ == "_main__":
    main()
