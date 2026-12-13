import bot


def get_history_item(item_id, tg_id):
    with bot.db() as conn:
        return conn.execute(
            "SELECT * FROM history WHERE id = ? AND tg_id = ?", (item_id, tg_id)
        ).fetchone()


bot.get_history_item = get_history_item
bot.main()
