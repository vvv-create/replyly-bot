import json

import bot

BOT_USERNAME = "replyly_free_bot"
MENTION = "@" + BOT_USERNAME
SAMPLES_LIMIT = 40
CHAT_LIMIT = 12


def get_history_item(item_id, tg_id):
    with bot.db() as conn:
        return conn.execute(
            "SELECT * FROM history WHERE id = ? AND tg_id = ?", (item_id, tg_id)
        ).fetchone()


bot.get_history_item = get_history_item

_private_handler = bot.handle_message


def _path(kind, key):
    return bot.DATA_DIR / f"{kind}_{key}.json"


def _load(kind, key, default):
    try:
        return json.loads(_path(kind, key).read_text(encoding="utf-8"))
    except Exception:
        return default()


def _save(kind, key, value):
    try:
        _path(kind, key).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def add_sample(tg_id, text):
    samples = _load("samples", tg_id, list)
    samples.append(text[:300])
    _save("samples", tg_id, samples[-SAMPLES_LIMIT:])


def get_samples(tg_id):
    return _load("samples", tg_id, list)


def add_to_context(chat_id, author, text):
    lines = _load("chat", chat_id, list)
    lines.append(f"{author}: {text[:300]}")
    _save("chat", chat_id, lines[-CHAT_LIMIT:])


def get_context(chat_id):
    return _load("chat", chat_id, list)


def summarize_style(tg_id):
    samples = get_samples(tg_id)[-15:]
    if len(samples) < 3:
        return None
    client = bot.gc_client()
    if client is None:
        return None
    try:
        from gigachat.models import Chat, Messages, MessagesRole

        prompt = (
            "\u041d\u0438\u0436\u0435 \u043c\u043e\u0438 \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u044f \u0438\u0437 \u0447\u0430\u0442\u043e\u0432. \u041e\u043f\u0438\u0448\u0438 \u043c\u043e\u0439 \u0441\u0442\u0438\u043b\u044c \u043e\u0431\u0449\u0435\u043d\u0438\u044f \u0432 \u0434\u0432\u0443\u0445-\u0442\u0440\u0451\u0445 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f\u0445: "
            "\u0442\u043e\u043d, \u0434\u043b\u0438\u043d\u0430 \u0444\u0440\u0430\u0437, \u044d\u043c\u043e\u0434\u0437\u0438, \u0445\u0430\u0440\u0430\u043a\u0442\u0435\u0440\u043d\u044b\u0435 \u0441\u043b\u043e\u0432\u0435\u0447\u043a\u0438. \u0411\u0435\u0437 \u0441\u043f\u0438\u0441\u043a\u043e\u0432 \u0438 \u0431\u0435\u0437 \u043f\u0440\u0438\u043c\u0435\u0440\u043e\u0432.\n\n"
            + "\n".join(samples)
        )
        resp = client.chat(
            Chat(
                messages=[Messages(role=MessagesRole.USER, content=prompt)],
                model=bot.GC_MODEL,
                temperature=0.3,
                max_tokens=200,
            )
        )
        return (resp.choices[0].message.content or "").strip() or None
    except Exception:
        return None


SMART_PROMPT = (
    "\u0422\u044b \u2014 \u043b\u0438\u0447\u043d\u044b\u0439 \u043f\u043e\u043c\u043e\u0449\u043d\u0438\u043a \u043f\u043e \u043f\u0435\u0440\u0435\u043f\u0438\u0441\u043a\u0435. \u0422\u0435\u0431\u0435 \u0434\u0430\u044e\u0442 \u0444\u0440\u0430\u0433\u043c\u0435\u043d\u0442 \u0434\u0438\u0430\u043b\u043e\u0433\u0430 \u0438\u043b\u0438 \u0441\u043a\u0440\u0438\u043d\u0448\u043e\u0442 \u0447\u0430\u0442\u0430, "
    "\u0438 \u043d\u0443\u0436\u043d\u043e \u043f\u043e\u0434\u0441\u043a\u0430\u0437\u0430\u0442\u044c, \u0447\u0442\u043e \u043e\u0442\u0432\u0435\u0442\u0438\u0442\u044c. \u0421\u043d\u0430\u0447\u0430\u043b\u0430 \u043e\u043f\u0440\u0435\u0434\u0435\u043b\u0438, \u043a\u0442\u043e \u043f\u043e\u0441\u043b\u0435\u0434\u043d\u0438\u043c \u043d\u0430\u043f\u0438\u0441\u0430\u043b: "
    "\u0435\u0441\u043b\u0438 \u0441\u043e\u0431\u0435\u0441\u0435\u0434\u043d\u0438\u043a \u2014 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0438 \u043e\u0442\u0432\u0435\u0442 \u043e\u0442 \u043c\u043e\u0435\u0433\u043e \u0438\u043c\u0435\u043d\u0438; \u0435\u0441\u043b\u0438 \u043f\u043e\u0441\u043b\u0435\u0434\u043d\u0438\u043c \u043f\u0438\u0441\u0430\u043b \u044f \u2014 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0438, "
    "\u0447\u0442\u043e \u043d\u0430\u043f\u0438\u0441\u0430\u0442\u044c \u0434\u0430\u043b\u044c\u0448\u0435, \u0447\u0442\u043e\u0431\u044b \u043f\u0440\u043e\u0434\u043e\u043b\u0436\u0438\u0442\u044c \u0440\u0430\u0437\u0433\u043e\u0432\u043e\u0440. \u0423\u0447\u0438\u0442\u044b\u0432\u0430\u0439 \u0441\u043c\u044b\u0441\u043b \u0432\u0441\u0435\u0439 \u043f\u0435\u0440\u0435\u043f\u0438\u0441\u043a\u0438, "
    "\u043d\u0435 \u0438\u0441\u043f\u043e\u043b\u044c\u0437\u0443\u0439 \u043e\u0431\u0449\u0438\u0435 \u0434\u0435\u0436\u0443\u0440\u043d\u044b\u0435 \u0444\u0440\u0430\u0437\u044b, \u043e\u0442\u0432\u0435\u0447\u0430\u0439 \u043f\u043e \u0441\u0443\u0449\u0435\u0441\u0442\u0432\u0443 \u0438 \u0436\u0438\u0432\u043e, \u043a\u0430\u043a \u0440\u0435\u0430\u043b\u044c\u043d\u044b\u0439 \u0447\u0435\u043b\u043e\u0432\u0435\u043a "
    "\u0432 \u043c\u0435\u0441\u0441\u0435\u043d\u0434\u0436\u0435\u0440\u0435. \u041a\u0430\u0436\u0434\u044b\u0439 \u0432\u0430\u0440\u0438\u0430\u043d\u0442 \u2014 1\u20132 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f, \u0432\u0430\u0440\u0438\u0430\u043d\u0442\u044b \u0440\u0430\u0437\u043d\u044b\u0435 \u043f\u043e \u0441\u043c\u044b\u0441\u043b\u0443. "
    "\u0411\u0435\u0437 \u043f\u043e\u044f\u0441\u043d\u0435\u043d\u0438\u0439, \u0431\u0435\u0437 \u043a\u0430\u0432\u044b\u0447\u0435\u043a, \u0431\u0435\u0437 markdown. \u0412\u0435\u0440\u043d\u0438 \u0440\u043e\u0432\u043d\u043e \u0442\u0440\u0438 \u0432\u0430\u0440\u0438\u0430\u043d\u0442\u0430 \u0432 \u0444\u043e\u0440\u043c\u0430\u0442\u0435:\n"
    "1. ...\n2. ...\n3. ..."
)

PHOTO_PROMPT = (
    "\u041d\u0430 \u0438\u0437\u043e\u0431\u0440\u0430\u0436\u0435\u043d\u0438\u0438 \u2014 \u0441\u043a\u0440\u0438\u043d\u0448\u043e\u0442 \u043f\u0435\u0440\u0435\u043f\u0438\u0441\u043a\u0438 \u0432 \u043c\u0435\u0441\u0441\u0435\u043d\u0434\u0436\u0435\u0440\u0435. \u041c\u043e\u0438 (\u0438\u0441\u0445\u043e\u0434\u044f\u0449\u0438\u0435) \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u044f \u043e\u0431\u044b\u0447\u043d\u043e "
    "\u0440\u0430\u0441\u043f\u043e\u043b\u043e\u0436\u0435\u043d\u044b \u0441\u043f\u0440\u0430\u0432\u0430 \u0438 \u0432\u044b\u0434\u0435\u043b\u0435\u043d\u044b \u0446\u0432\u0435\u0442\u043e\u043c, \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u044f \u0441\u043e\u0431\u0435\u0441\u0435\u0434\u043d\u0438\u043a\u0430 \u2014 \u0441\u043b\u0435\u0432\u0430 \u0438 \u0441\u0432\u0435\u0442\u043b\u044b\u0435. "
    "\u0421\u043d\u0430\u0447\u0430\u043b\u0430 \u043e\u043f\u0440\u0435\u0434\u0435\u043b\u0438, \u043a\u0430\u043a\u0438\u0435 \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u044f \u043c\u043e\u0438, \u0430 \u043a\u0430\u043a\u0438\u0435 \u0441\u043e\u0431\u0435\u0441\u0435\u0434\u043d\u0438\u043a\u0430, \u0438 \u043a\u0442\u043e \u043d\u0430\u043f\u0438\u0441\u0430\u043b \u043f\u043e\u0441\u043b\u0435\u0434\u043d\u0438\u043c. "
    "\u041e\u0442\u0432\u0435\u0442\u044c \u043d\u0430 \u043f\u043e\u0441\u043b\u0435\u0434\u043d\u0435\u0435 \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u0435 \u0441\u043e\u0431\u0435\u0441\u0435\u0434\u043d\u0438\u043a\u0430, \u0430 \u0435\u0441\u043b\u0438 \u043f\u043e\u0441\u043b\u0435\u0434\u043d\u0438\u043c \u043f\u0438\u0441\u0430\u043b \u044f \u2014 \u043f\u0440\u043e\u0434\u043e\u043b\u0436\u0438 \u0440\u0430\u0437\u0433\u043e\u0432\u043e\u0440."
)


def build_user_prompt(source, tone, style, photo):
    tone_label, tone_hint = bot.TONES.get(tone, bot.TONES["friendly"])
    parts = [f"\u0422\u043e\u043d \u043e\u0442\u0432\u0435\u0442\u0430: {tone_label} \u2014 {tone_hint}."]
    if style:
        parts.append(f"\u041c\u043e\u0439 \u0441\u0442\u0438\u043b\u044c \u043e\u0431\u0449\u0435\u043d\u0438\u044f: {style}")
    if source:
        parts.append("\u041f\u0435\u0440\u0435\u043f\u0438\u0441\u043a\u0430:\n" + source.strip())
    if photo:
        parts.append(PHOTO_PROMPT)
    parts.append("\u0414\u0430\u0439 \u0442\u0440\u0438 \u0432\u0430\u0440\u0438\u0430\u043d\u0442\u0430 \u043e\u0442\u0432\u0435\u0442\u0430.")
    return "\n\n".join(parts)


def smart_ask_model(source, tone, style, image=None):
    client = bot.gc_client()
    if client is None:
        return None, "no_key"
    prompt = build_user_prompt(source, tone, style, bool(image))
    try:
        from gigachat.models import Chat, Messages, MessagesRole

        if image:
            uploaded = client.upload_file(("screen.jpg", image, "image/jpeg"), purpose="general")
            message = Messages(role=MessagesRole.USER, content=prompt, attachments=[uploaded.id_])
        else:
            message = Messages(role=MessagesRole.USER, content=prompt)
        response = client.chat(
            Chat(
                messages=[
                    Messages(role=MessagesRole.SYSTEM, content=SMART_PROMPT),
                    message,
                ],
                model=bot.GC_MODEL,
                temperature=0.85,
                max_tokens=600,
            )
        )
        content = response.choices[0].message.content or ""
        variants = bot.parse_variants(content)
        if not variants:
            return None, "empty"
        return variants, None
    except Exception as exc:
        bot.log.exception("gigachat error")
        return None, str(exc)


bot.ask_model = smart_ask_model


def handle_group(message):
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    author = message.get("from", {})
    tg_id = author.get("id")
    name = author.get("first_name") or author.get("username") or "\u041a\u0442\u043e-\u0442\u043e"
    text = (message.get("text") or "").strip()
    if not text or author.get("is_bot"):
        return

    command = text.split()[0].split("@")[0].lower()
    if command == "/ping":
        bot.send(chat_id, "pong")
        return

    if command in {"/start", "/help"}:
        bot.send(
            chat_id,
            "\u0414\u043e\u0431\u0430\u0432\u044c \u043c\u0435\u043d\u044f \u0432 \u0447\u0430\u0442 \u0438 \u0432\u043a\u043b\u044e\u0447\u0438 privacy off \u0432 @BotFather \u2014 \u044f \u0447\u0438\u0442\u0430\u044e \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u044f "
            "\u0438 \u043f\u043e \u0443\u043f\u043e\u043c\u0438\u043d\u0430\u043d\u0438\u044e " + MENTION + " \u043f\u043e\u0434\u0441\u043a\u0430\u0437\u044b\u0432\u0430\u044e, \u0447\u0442\u043e \u043e\u0442\u0432\u0435\u0442\u0438\u0442\u044c.",
        )
        return

    add_to_context(chat_id, name, text)
    if not text.startswith("/"):
        add_sample(tg_id, text)

    replied = ((message.get("reply_to_message") or {}).get("from") or {}).get("username")
    if MENTION not in text and replied != BOT_USERNAME:
        return

    clean = text.replace(MENTION, "").strip()
    if len(clean) < 3:
        bot.send(chat_id, "\u041d\u0430\u043f\u0438\u0448\u0438 \u043f\u043e\u0441\u043b\u0435 \u0443\u043f\u043e\u043c\u0438\u043d\u0430\u043d\u0438\u044f, \u0447\u0442\u043e \u043d\u0443\u0436\u043d\u043e \u043e\u0442\u0432\u0435\u0442\u0438\u0442\u044c.")
        return

    profile = bot.get_user(tg_id)
    context = "\n".join(get_context(chat_id))
    source = context if context else clean
    variants, error = bot.ask_model(source, profile["tone"] or "friendly", profile["style"] or "")
    if variants is None:
        bot.send(chat_id, "\u041d\u0435 \u043f\u043e\u043b\u0443\u0447\u0438\u043b\u043e\u0441\u044c \u0441\u0433\u0435\u043d\u0435\u0440\u0438\u0440\u043e\u0432\u0430\u0442\u044c \u043e\u0442\u0432\u0435\u0442, \u043f\u043e\u043f\u0440\u043e\u0431\u0443\u0439 \u0435\u0449\u0451 \u0440\u0430\u0437 \u0447\u0435\u0440\u0435\u0437 \u043c\u0438\u043d\u0443\u0442\u0443.")
        return
    bot.add_history(tg_id, source, "\n".join(variants))
    bot.send(chat_id, bot.format_result(variants, profile["tone"] or "friendly"))


def handle_private(message):
    chat_id = message.get("chat", {}).get("id")
    tg_id = message.get("from", {}).get("id")
    text = (message.get("text") or "").strip()
    if text == "/ping":
        bot.send(chat_id, "pong")
        return
    if text == "/learn":
        style = summarize_style(tg_id)
        if not style:
            bot.send(
                chat_id,
                "\u041f\u043e\u043a\u0430 \u043c\u0430\u043b\u043e \u0434\u0430\u043d\u043d\u044b\u0445: \u043d\u0430\u043f\u0438\u0448\u0438 \u043c\u043d\u0435 5\u201310 \u0441\u0432\u043e\u0438\u0445 \u0441\u043e\u043e\u0431\u0449\u0435\u043d\u0438\u0439 \u0438\u043b\u0438 \u0434\u043e\u0431\u0430\u0432\u044c \u043c\u0435\u043d\u044f \u0432 \u0447\u0430\u0442 "
                "\u0441 privacy off, \u0447\u0442\u043e\u0431\u044b \u044f \u0441\u043e\u0431\u0440\u0430\u043b \u043c\u0430\u043d\u0435\u0440\u0443.",
            )
            return
        bot.set_user_field(tg_id, "style", style)
        bot.send(chat_id, "\u0417\u0430\u043f\u043e\u043c\u043d\u0438\u043b \u043c\u0430\u043d\u0435\u0440\u0443 \u043e\u0431\u0449\u0435\u043d\u0438\u044f:\n" + style, bot.MAIN_KB)
        return
    return _private_handler(message)


def handle_message(message):
    chat = message.get("chat", {})
    if chat.get("type") in {"group", "supergroup"}:
        return handle_group(message)
    return handle_private(message)


bot.handle_message = handle_message
bot.main()
