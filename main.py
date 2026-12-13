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
            "ÐÐ¸Ð¶Ðµ Ð¼Ð¾Ð¸ ÑÐ¾Ð¾Ð±Ñ‰ÐµÐ½Ð¸Ñ Ð¸Ð· Ñ‡Ð°Ñ‚Ð¾Ð². ÐžÐ¿Ð¸ÑˆÐ¸ Ð¼Ð¾Ð¹ ÑÑ‚Ð¸Ð»ÑŒ Ð¾Ð±Ñ‰ÐµÐ½Ð¸Ñ Ð² Ð´Ð²ÑƒÑ…-Ñ‚Ñ€Ñ‘Ñ… Ð¿Ñ€ÐµÐ´Ð»Ð¾Ð¶ÐµÐ½Ð¸ÑÑ…: "
            "Ñ‚Ð¾Ð½, Ð´Ð»Ð¸Ð½Ð° Ñ„Ñ€Ð°Ð·, ÑÐ¼Ð¾Ð´Ð·Ð¸, Ñ…Ð°Ñ€Ð°ÐºÑ‚ÐµÑ€Ð½Ñ‹Ðµ ÑÐ»Ð¾Ð²ÐµÑ‡ÐºÐ¸. Ð‘ÐµÐ· ÑÐ¿Ð¸ÑÐºÐ¾Ð² Ð¸ Ð±ÐµÐ· Ð¿Ñ€Ð¸Ð¼ÐµÑ€Ð¾Ð².\n\n"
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


def handle_group(message):
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    author = message.get("from", {})
    tg_id = author.get("id")
    name = author.get("first_name") or author.get("username") or "ÐšÑ‚Ð¾-Ñ‚Ð¾"
    text = (message.get("text") or "").strip()
    if not text or author.get("is_bot"):
        return

    command = text.split()[0].split("@")[0].lower()
    if command in {"/start", "/help"}:
        bot.send(
            chat_id,
            "Ð”Ð¾Ð±Ð°Ð²ÑŒ Ð¼ÐµÐ½Ñ Ð² Ñ‡Ð°Ñ‚ Ð¸ Ð²ÐºÐ»ÑŽÑ‡Ð¸ privacy off Ð² @BotFather â€” Ñ Ñ‡Ð¸Ñ‚Ð°ÑŽ ÑÐ¾Ð¾Ð±Ñ‰ÐµÐ½Ð¸Ñ "
            "Ð¸ Ð¿Ð¾ ÑƒÐ¿Ð¾Ð¼Ð¸Ð½Ð°Ð½Ð¸ÑŽ " + MENTION + " Ð¿Ð¾Ð´ÑÐºÐ°Ð·Ñ‹Ð²Ð°ÑŽ, Ñ‡Ñ‚Ð¾ Ð¾Ñ‚Ð²ÐµÑ‚Ð¸Ñ‚ÑŒ.",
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
        bot.send(chat_id, "ÐÐ°Ð¿Ð¸ÑˆÐ¸ Ð¿Ð¾ÑÐ»Ðµ ÑƒÐ¿Ð¾Ð¼Ð¸Ð½Ð°Ð½Ð¸Ñ, Ñ‡Ñ‚Ð¾ Ð½ÑƒÐ¶Ð½Ð¾ Ð¾Ñ‚Ð²ÐµÑ‚Ð¸Ñ‚ÑŒ.")
        return

    profile = bot.get_user(tg_id)
    context = "\n".join(get_context(chat_id))
    source = context if context else clean
    variants, error = bot.ask_model(source, profile["tone"] or "friendly", profile["style"] or "")
    if variants is None:
        bot.send(chat_id, "ÐÐµ Ð¿Ð¾Ð»ÑƒÑ‡Ð¸Ð»Ð¾ÑÑŒ ÑÐ³ÐµÐ½ÐµÑ€Ð¸Ñ€Ð¾Ð²Ð°Ñ‚ÑŒ Ð¾Ñ‚Ð²ÐµÑ‚, Ð¿Ð¾Ð¿Ñ€Ð¾Ð±ÑƒÐ¹ ÐµÑ‰Ñ‘ Ñ€Ð°Ð· Ñ‡ÐµÑ€ÐµÐ· Ð¼Ð¸Ð½ÑƒÑ‚Ñƒ.")
        return
    bot.add_history(tg_id, source, "\n".join(variants))
    bot.send(chat_id, bot.format_result(variants, profile["tone"] or "friendly"))


def handle_private(message):
    chat_id = message.get("chat", {}).get("id")
    tg_id = message.get("from", {}).get("id")
    text = (message.get("text") or "").strip()
    if text == "/learn":
        style = summarize_style(tg_id)
        if not style:
            bot.send(
                chat_id,
                "ÐŸÐ¾ÐºÐ° Ð¼Ð°Ð»Ð¾ Ð´Ð°Ð½Ð½Ñ‹Ñ…: Ð½Ð°Ð¿Ð¸ÑˆÐ¸ Ð¼Ð½Ðµ 5â€“10 ÑÐ²Ð¾Ð¸Ñ… ÑÐ¾Ð¾Ð±Ñ‰ÐµÐ½Ð¸Ð¹ Ð¸Ð»Ð¸ Ð´Ð¾Ð±Ð°Ð²ÑŒ Ð¼ÐµÐ½Ñ Ð² Ñ‡Ð°Ñ‚ "
                "Ñ privacy off, Ñ‡Ñ‚Ð¾Ð±Ñ‹ Ñ ÑÐ¾Ð±Ñ€Ð°Ð» Ð¼Ð°Ð½ÐµÑ€Ñƒ.",
            )
            return
        bot.set_user_field(tg_id, "style", style)
        bot.send(chat_id, "Ð—Ð°Ð¿Ð¾Ð¼Ð½Ð¸Ð» Ð¼Ð°Ð½ÐµÑ€Ñƒ Ð¾Ð±Ñ‰ÐµÐ½Ð¸Ñ:\n" + style, bot.MAIN_KB)
        return
    return _private_handler(message)


def handle_message(message):
    chat = message.get("chat", {})
    if chat.get("type") in {"group", "supergroup"}:
        return handle_group(message)
    return handle_private(message)


bot.handle_message = handle_message
bot.main()
