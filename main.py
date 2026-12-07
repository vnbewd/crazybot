# -*- coding: utf-8 -*-
import logging
import shutil

from telegram import BotCommand, BotCommandScopeDefault, Update
from telegram.ext import (ApplicationBuilder, CallbackQueryHandler,
                          CommandHandler, MessageHandler, filters)

import config, db
from crazybot_tools.ptb_bridge import attach_to_crazybot
from handlers import daily, fallback, games, group, menu, nav, screens, states

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    level=logging.INFO)
log = logging.getLogger("crazybot")


async def cmd_reply(update: Update, ctx):
    """Admin: /reply <user_id> <nội dung> — trả lời góp ý."""
    u = update.effective_user
    if u.id != config.ADMIN_ID:
        await update.message.reply_text("Chỉ admin dùng được lệnh này.")
        return
    if len(ctx.args) < 2:
        await update.message.reply_text("Dùng: /reply <user_id> <nội dung>")
        return
    try:
        target = int(ctx.args[0])
    except ValueError:
        await update.message.reply_text("user_id phải là số.")
        return
    text = " ".join(ctx.args[1:])
    try:
        await ctx.bot.send_message(target, "💬 *Admin trả lời:* " + text,
                                   parse_mode="Markdown")
        await update.message.reply_text("Đã gửi.")
    except Exception as e:
        await update.message.reply_text(f"Không gửi được: {e}")


async def cmd_id(update: Update, ctx):
    """ /id — xem id của bạn và của nhóm. """
    u = update.effective_user
    chat = update.effective_chat
    await update.message.reply_text(
        f"👤 user_id: <code>{u.id}</code>\n💬 chat_id: <code>{chat.id}</code>",
        parse_mode="HTML")


COMMANDS = {
    "vi": [("start", "Bắt đầu / mở bảng chính"), ("menu", "Mở lại bảng chính"),
           ("daily", "Nhận quà mỗi ngày"), ("ref", "Link mời bạn"),
           ("tools", "Bộ 13 công cụ"), ("games", "🎮 Games"), ("group", "Quản lý nhóm"),
           ("lang", "Đổi ngôn ngữ"), ("id", "Xem user_id / chat_id")],
    "en": [("start", "Start / open main menu"), ("menu", "Reopen main menu"),
           ("daily", "Claim daily gift"), ("ref", "Your invite link"),
           ("tools", "Toolkit (13 tools)"), ("games", "🎮 Games"), ("group", "Group management"),
           ("lang", "Change language"), ("id", "Show user_id / chat_id")],
    "zh": [("start", "开始 / 打开主菜单"), ("menu", "重新打开主菜单"),
           ("daily", "领取每日补给"), ("ref", "我的邀请链接"),
           ("tools", "13 个工具"), ("games", "🎮 游戏"), ("group", "群组管理"),
           ("lang", "切换语言"), ("id", "查看 user_id / chat_id")],
}


async def _post_init(app) -> None:
    """Đăng ký menu lệnh (nút ☰ bên trái ô nhập) cho cả 3 ngôn ngữ."""
    # Báo rõ tool nào không nạp được (thiếu thư viện) để quản trị viên thấy ngay trong log
    try:
        from crazybot_tools.tools import MODULES, MISSING
        log.info("Công cụ nạp được: %s/%s", len(MODULES),
                 len(MODULES) + len(MISSING))
        for name, why in MISSING.items():
            log.warning("Tool KHÔNG nạp được: %s — %s", name, why)
    except Exception:
        log.exception("kiểm tra danh sách công cụ")
    if not shutil.which("ffmpeg"):
        log.warning("Máy chủ chưa có ffmpeg → các mục xuất video/GIF sẽ báo thiếu.")
    for code, items in COMMANDS.items():
        try:
            await app.bot.set_my_commands(
                [BotCommand(name, desc) for name, desc in items],
                scope=BotCommandScopeDefault(), language_code=code)
        except Exception as e:
            log.warning("set_my_commands(%s): %s", code, e)
    me = await app.bot.get_me()
    log.info("Đã đăng nhập @%s (id=%s)", me.username, me.id)


def main() -> None:
    db.init_db()

    app = (ApplicationBuilder()
           .token(config.BOT_TOKEN)
           .concurrent_updates(False)     # 1 update/lúc → tránh đua DB
           .post_init(_post_init)
           .build())

    # Gắn bộ công cụ vào crazybot
    adapter = attach_to_crazybot(app, brand_name="crazybot")
    app.bot_data["ct_adapter"] = adapter      # để nút 🛠 TOOLS mở đúng bộ công cụ

    # ─── Nhóm: chạy trước để lọc từ cấm / chống spam ───
    app.add_handler(CommandHandler("setup", group.cmd_setup), group=-3)
    app.add_handler(CommandHandler("welcome", group.cmd_welcome), group=-3)
    app.add_handler(CommandHandler("rules", group.cmd_rules), group=-3)
    app.add_handler(CommandHandler("ban", group.cmd_banwords), group=-3)
    app.add_handler(CommandHandler("antispam", group.cmd_antispam), group=-3)
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS,
                                   group.on_new_members), group=-3)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS,
                                   group.on_group_text), group=-3)

    # ─── Hàng nút cố định dưới ô nhập: ☰ MENU · 🎮 GAMES · 🛠 TOOLS ───
    # group=-2: chạy trước phiên chờ nhập (-1) để bấm nút là huỷ phiên luôn.
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, nav.on_nav),
        group=-2)

    # ─── Phiên chờ nhập (góp ý, sửa cài đặt nhóm) ───
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,
                                   states.on_state_text), group=-1)

    # ─── Lệnh ───
    app.add_handler(CommandHandler("start", menu.cmd_start))
    app.add_handler(CommandHandler("menu", states.cmd_menu))
    app.add_handler(CommandHandler("daily", menu.cmd_daily))
    app.add_handler(CommandHandler("ref", menu.cmd_ref))
    app.add_handler(CommandHandler("games", games.cmd_games))
    app.add_handler(CommandHandler("lang", menu.show_lang))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("reply", cmd_reply))

    # ─── Nút ───
    app.add_handler(CallbackQueryHandler(menu.show_main, pattern=r"^m:main$"))
    app.add_handler(CallbackQueryHandler(menu.show_lang, pattern=r"^m:lang$"))
    app.add_handler(CallbackQueryHandler(menu.set_lang,  pattern=r"^lang:set:"))
    app.add_handler(CallbackQueryHandler(daily.show_daily, pattern=r"^m:daily$"))
    app.add_handler(CallbackQueryHandler(daily.claim_daily, pattern=r"^act:daily:claim$"))

    app.add_handler(CallbackQueryHandler(games.show_games, pattern=r"^m:games$"))
    app.add_handler(CallbackQueryHandler(games.show_games, pattern=r"^gm:list$"))
    app.add_handler(CallbackQueryHandler(games.start_search, pattern=r"^gm:search$"))
    app.add_handler(CallbackQueryHandler(games.game_detail, pattern=r"^gm:g:"))
    app.add_handler(CallbackQueryHandler(screens.show_invite, pattern=r"^m:invite$"))
    app.add_handler(CallbackQueryHandler(screens.show_points, pattern=r"^m:points$"))
    app.add_handler(CallbackQueryHandler(screens.show_topup, pattern=r"^m:topup$"))
    app.add_handler(CallbackQueryHandler(screens.request_topup, pattern=r"^top:req:"))
    app.add_handler(CallbackQueryHandler(screens.topup_decision, pattern=r"^top:(ok|no):"))
    app.add_handler(CallbackQueryHandler(screens.show_newchat, pattern=r"^m:newchat$"))
    app.add_handler(CallbackQueryHandler(screens.do_newchat, pattern=r"^act:newchat$"))
    app.add_handler(CallbackQueryHandler(screens.show_wipe, pattern=r"^m:wipe$"))
    app.add_handler(CallbackQueryHandler(screens.wipe_step, pattern=r"^act:wipe:"))
    app.add_handler(CallbackQueryHandler(screens.show_feedback, pattern=r"^m:feedback$"))
    app.add_handler(CallbackQueryHandler(screens.feedback_write, pattern=r"^act:fb:write$"))
    app.add_handler(CallbackQueryHandler(screens.show_group, pattern=r"^m:group$"))
    app.add_handler(CallbackQueryHandler(screens.group_card, pattern=r"^grp:\-?\d+$"))
    app.add_handler(CallbackQueryHandler(screens.group_edit, pattern=r"^grp:set:"))
    app.add_handler(CallbackQueryHandler(screens.group_toggle, pattern=r"^grp:toggle:"))
    app.add_handler(CallbackQueryHandler(screens.close_menu, pattern=r"^m:close$"))
    app.add_handler(CallbackQueryHandler(menu.noop, pattern=r"^noop$"))

    # Lưới an toàn: nút lạ không để quay mãi
    app.add_handler(CallbackQueryHandler(menu.noop, pattern=r"^m:"))

    # ─── Lưới an toàn cuối: chữ lạ, nút cũ, lỗi bất ngờ ───
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,
                                   fallback.on_unknown_text), group=9)
    app.add_handler(CallbackQueryHandler(fallback.on_unknown_cb), group=9)
    app.add_error_handler(fallback.on_error)

    log.info("Bot đang chạy...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
