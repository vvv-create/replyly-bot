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
    "Ð¯ Ð¿Ð¾Ð´ÑÐºÐ°Ð·Ñ‹Ð²Ð°ÑŽ Ð¾Ñ‚Ð²ÐµÑ‚Ñ‹ Ð² Ð¿ÐµÑ€ÐµÐ¿Ð¸ÑÐºÐµ. Ð’ Ð³Ñ€ÑƒÐ¿Ð¿Ðµ Ð²Ñ‹Ð·Ð¾Ð²Ð¸ Ð¼ÐµÐ½Ñ Ñ‚Ð°Ðº: "
    + MENTION
    + " Ð¸ Ñ‚ÐµÐºÑÑ‚ Ð¿ÐµÑ€ÐµÐ¿Ð¸ÑÐºÐ¸ â€” Ð²ÐµÑ€Ð½Ñƒ Ñ‚Ñ€Ð¸ Ð²Ð°Ñ€Ð¸Ð°Ð½Ñ‚Ð° Ð¾Ñ‚Ð²ÐµÑ‚Ð°."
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
        bot.send(chat_id, "ÐÐ°Ð¿Ð¸ÑˆÐ¸ Ð¿Ð¾ÑÐ»Ðµ ÑƒÐ¿Ð¾Ð¼Ð¸Ð½Ð°Ð½Ð¸Ñ Ñ‚ÐµÐºÑÑ‚ Ð¿ÐµÑ€ÐµÐ¿Ð¸ÑÐºÐ¸ â€” Ð¿Ð¾Ð´ÑÐºÐ°Ð¶Ñƒ Ð¾Ñ‚Ð²ÐµÑ‚.")
        return

    profile = bot.get_user(tg_id)
    tone = profile["tone"] or "friendly"
    variants, error = bot.ask_model(clean, tone, profile["style"] or "")
    if variants is None:
        bot.send(chat_id, "ÐÐµ Ð¿Ð¾Ð»ÑƒÑ‡Ð¸Ð»Ð¾ÑÑŒ ÑÐ³ÐµÐ½ÐµÑ€Ð¸Ñ€Ð¾Ð²Ð°Ñ‚ÑŒ Ð¾Ñ‚Ð²ÐµÑ‚, Ð¿Ð¾Ð¿Ñ€Ð¾Ð±ÑƒÐ¹ ÐµÑ‰Ñ‘ Ñ€Ð°Ð· Ñ‡ÐµÑ€ÐµÐ· Ð¼Ð¸Ð½ÑƒÑ‚Ñƒ.")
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
