import bot

BOT_USERNAME = "replyly_free_bot"


def get_history_item(item_id, tg_id):
    with bot.db() as conn:
        return conn.execute(
            "SELECT * FROM history WHERE id = ? AND tg_id = ?", (item_id, tg_id)
        ).fetchone()


bot.get_history_item = get_history_item

_private_handler = bot.handle_message
MENTION = "@" + BOT_USERNAME
GROUP_HINT = (
    "Я подсказываю ответы в переписке. В группее вызови меня так: "
    + MENTION
    + " и текст переписки — верну три варианта ответа."
)


def handle_group(message):
    chat = message.get("chat", {})
    chat_id = chat.get("id")
    text = (message.get("text") or "").strip()
    author = message.get("from", {})
    tg_id = author.get("id")
    if not text:
        return

    command = text.split()[0].split("@")[0].lower()
    if command in {"/start", "/help"}:
        bot.send(chat_id, GROUP_HINT)
        return

    replied_username = ((message.get("reply_to_message") or {}).get("from") or {}).get("username")
    if MENTION not in text and replied_username != BOT_USERNAME:
        return

    clean = text.replace(MENTION, "").strip()
    if len(clean) < 3:
        bot.send(chat_id, "Напиши после упоминания текст переписки — подскажу ответ.")
        return

    profile = bot.get_user(tg_id)
    tone = profile["tone"] or "friendly"
    variants, error = bot.ask_model(clean, tone, profile["style"] or "")
    if variants is None:
        bot.send(chat_id, "Не получилось сгенерировать ответ, попробуй ещё раз через минуту.")
        return
    bot.add_history(tg_id, clean, "\n".join(variants))
    bot.send(chat_id, bot.format_result(variants, tone))


def handle_message(message):
    chat = message.get("chat", {})
    if chat.get("type") in {"group", "supergroup"}:
        return handle_group(message)
    return _private_handler(message)


bot.handle_message = handle_message
bot.main()
