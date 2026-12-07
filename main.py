# -*- coding: utf-8 -*-
import logging

from telegram.ext import (ApplicationBuilder, CommandHandler,
                          CallbackQueryHandler)

import config, db
from crazybot_tools.ptb_bridge import attach_to_crazybot
from handlers import menu, daily

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    level=logging.INFO)
log = logging.getLogger("crazybot")


def main() -> None:
    db.init_db()

    app = (ApplicationBuilder()
           .token(config.BOT_TOKEN)
           .concurrent_updates(False)     # 1 update/lúc → tránh đua DB
           .build())

    # Gắn bộ công cụ vào crazybot
    attach_to_crazybot(app, brand_name="crazybot")

    # Lệnh
    app.add_handler(CommandHandler("start", menu.cmd_start))
    app.add_handler(CommandHandler("daily", menu.cmd_daily))
    app.add_handler(CommandHandler("lang", menu.show_lang))

    # Nút
    app.add_handler(CallbackQueryHandler(menu.show_main, pattern=r"^m:main$"))
    app.add_handler(CallbackQueryHandler(menu.show_lang, pattern=r"^m:lang$"))
    app.add_handler(CallbackQueryHandler(menu.set_lang,  pattern=r"^lang:set:"))
    app.add_handler(CallbackQueryHandler(daily.show_daily, pattern=r"^m:daily$"))
    app.add_handler(CallbackQueryHandler(daily.claim_daily, pattern=r"^act:daily:claim$"))
    app.add_handler(CallbackQueryHandler(menu.noop, pattern=r"^noop$"))

    log.info("Bot đang chạy...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()