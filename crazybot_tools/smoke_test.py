# -*- coding: utf-8 -*-
"""
smoke_test.py — chạy thử TOÀN BỘ nút và màn hình mà KHÔNG cần mạng / token thật.

    python smoke_test.py

Nó dựng bot thật (kernel PTB), giả lập Telegram, rồi bấm lần lượt:
  · mọi nút trong menu chính và trong bộ công cụ
  · mọi nút trong các màn hình con (mời bạn, điểm, nạp, xoá, nhóm…)
  · nút duyệt nạp của admin
  · tin nhắn văn bản khi đang chờ nhập (góp ý, sửa cài đặt nhóm)

Mục đích: phát hiện nút bấm không phản hồi, màn hình trắng, key i18n thiếu,
và handler ném lỗi — đúng những lỗi khó thấy khi chỉ đọc code.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import traceback

os.environ.setdefault("BOT_TOKEN", "123456:TEST-TOKEN")
os.environ.setdefault("ADMIN_ID", "999")
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "smoke.db")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from telegram import Update                                    # noqa: E402
from telegram.ext import ApplicationBuilder, CallbackQueryHandler, MessageHandler  # noqa: E402
from telegram.ext._application import ApplicationHandlerStop  # noqa: E402

import config, db                                              # noqa: E402
import keyboards as kb                                         # noqa: E402
import main as botmain                                         # noqa: E402
from crazybot_tools import ui as tui                           # noqa: E402

USER_ID = 1001
CHAT_ID = 1001
ADMIN_ID = 999

calls: list[tuple] = []
problems: list[str] = []


def _ok(label: str) -> None:
    print(f"  ✓ {label}")


async def _rec(name):
    async def inner(*args, **kwargs):
        calls.append((name, args, kwargs))
        if name == "send_message":
            return None
        return True
    return inner


def build_app():
    db.init_db()
    app = (ApplicationBuilder()
           .token(config.BOT_TOKEN)
           .concurrent_updates(False)
           .build())
    botmain.attach_to_crazybot(app, brand_name="crazybot")

    # đăng ký y hệt main.main() nhưng không run_polling
    from telegram.ext import CommandHandler
    from handlers import daily, group, menu, screens, states

    app.add_handler(CommandHandler("setup", group.cmd_setup), group=-3)
    app.add_handler(CommandHandler("welcome", group.cmd_welcome), group=-3)
    app.add_handler(CommandHandler("rules", group.cmd_rules), group=-3)
    app.add_handler(CommandHandler("ban", group.cmd_banwords), group=-3)
    app.add_handler(CommandHandler("antispam", group.cmd_antispam), group=-3)
    from telegram.ext import filters as F
    app.add_handler(MessageHandler(F.StatusUpdate.NEW_CHAT_MEMBERS,
                                   group.on_new_members), group=-3)

    app.add_handler(MessageHandler(F.TEXT & ~F.COMMAND & F.ChatType.GROUPS,
                                   group.on_group_text), group=-3)
    app.add_handler(MessageHandler(F.TEXT & ~F.COMMAND, states.on_state_text), group=-1)

    app.add_handler(CommandHandler("start", menu.cmd_start))
    app.add_handler(CommandHandler("menu", states.cmd_menu))
    app.add_handler(CommandHandler("daily", menu.cmd_daily))
    app.add_handler(CommandHandler("ref", menu.cmd_ref))
    app.add_handler(CommandHandler("lang", menu.show_lang))
    app.add_handler(CommandHandler("id", botmain.cmd_id))
    app.add_handler(CommandHandler("reply", botmain.cmd_reply))

    app.add_handler(CallbackQueryHandler(menu.show_main, pattern=r"^m:main$"))
    app.add_handler(CallbackQueryHandler(menu.show_lang, pattern=r"^m:lang$"))
    app.add_handler(CallbackQueryHandler(menu.set_lang, pattern=r"^lang:set:"))
    app.add_handler(CallbackQueryHandler(daily.show_daily, pattern=r"^m:daily$"))
    app.add_handler(CallbackQueryHandler(daily.claim_daily, pattern=r"^act:daily:claim$"))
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
    app.add_handler(CallbackQueryHandler(menu.noop, pattern=r"^m:"))

    return app


async def patch_bot(app):
    """Thay tầng gọi mạng của Bot bằng bản ghi — không đụng tới Telegram thật."""
    import telegram

    for name in ("send_message", "edit_message_text", "delete_message",
                 "answer_callback_query", "send_photo", "send_document",
                 "copy_message", "send_chat_action"):

        async def stub(self, *args, __name=name, **kwargs):
            calls.append((__name, args, kwargs))
            return True if __name != "send_message" else None

        setattr(telegram.Bot, name, stub)


def make_cb_update(bot, data: str, uid: int = USER_ID):
    return Update.de_json({
        "update_id": 1,
        "callback_query": {
            "id": "cb1",
            "from": {"id": uid, "is_bot": False, "first_name": "Tester",
                     "username": "tester", "language_code": "vi"},
            "chat_instance": "x",
            "data": data,
            "message": {
                "message_id": 10, "date": 0, "text": "menu",
                "chat": {"id": CHAT_ID, "type": "private"},
                "from": {"id": 1, "is_bot": True, "first_name": "bot"},
            },
        },
    }, bot)


def make_text_update(bot, text: str, uid: int = USER_ID, chat_type: str = "private"):
    chat = {"id": CHAT_ID if chat_type == "private" else -100123, "type": chat_type}
    if chat_type != "private":
        chat["title"] = "Nhóm test"
    return Update.de_json({
        "update_id": 2,
        "message": {
            "message_id": 11, "date": 0, "text": text,
            "chat": chat,
            "from": {"id": uid, "is_bot": False, "first_name": "Tester",
                     "username": "tester", "language_code": "vi"},
        },
    }, bot)


async def dispatch_callback(app, data: str, uid: int = USER_ID):
    upd = make_cb_update(app.bot, data, uid)
    handled = False
    for hgroup in sorted(app.handlers):
        for h in app.handlers[hgroup]:
            if isinstance(h, CallbackQueryHandler):
                try:
                    chk = h.check_update(upd)
                except Exception:
                    chk = None
                if chk:
                    from telegram.ext import CallbackContext
                    ctx = CallbackContext(app, chat_id=CHAT_ID, user_id=uid)
                    try:
                        await h.callback(upd, ctx)
                    except ApplicationHandlerStop:
                        pass
                    await asyncio.sleep(0.05)   # để task của bộ công cụ chạy xong
                    handled = True
                    break
        if handled:
            break
    if not handled:
        problems.append(f"nút không có handler: {data}")
    return handled


async def dispatch_text(app, text: str, uid: int = USER_ID, chat_type="private"):
    upd = make_text_update(app.bot, text, uid, chat_type)
    handled = False
    for hgroup in sorted(app.handlers):
        for h in app.handlers[hgroup]:
            if isinstance(h, MessageHandler):
                try:
                    chk = h.check_update(upd)
                except Exception:
                    chk = None
                if chk:
                    from telegram.ext import CallbackContext
                    ctx = CallbackContext(app, chat_id=CHAT_ID, user_id=uid)
                    try:
                        await h.callback(upd, ctx)
                    except ApplicationHandlerStop:
                        pass
                    await asyncio.sleep(0.05)   # để task của bộ công cụ chạy xong
                    handled = True
                    break
        if handled:
            break
    return handled


def collect_buttons(markup) -> list[str]:
    out = []
    kb = getattr(markup, "inline_keyboard", None) or getattr(markup, "keyboard", None)
    if isinstance(markup, (list, tuple)):
        kb = markup
    for row in kb or []:
        for btn in row:
            data = getattr(btn, "callback_data", None)
            if data:
                out.append(data)
    return out


def all_main_buttons() -> list[str]:
    data = []
    data += collect_buttons(kb.kb_main("vi", False, 0).inline_keyboard)
    data += collect_buttons(kb.kb_daily("vi", False).inline_keyboard)
    data += collect_buttons(kb.kb_lang_current("vi").inline_keyboard)
    data += collect_buttons(kb.kb_invite("vi", "https://t.me/x?start=ref_1").inline_keyboard)
    data += collect_buttons(kb.kb_points("vi").inline_keyboard)
    data += collect_buttons(kb.kb_topup("vi").inline_keyboard)
    data += collect_buttons(kb.kb_topup_detail("vi", 1).inline_keyboard)
    data += collect_buttons(kb.kb_new_chat("vi").inline_keyboard)
    data += collect_buttons(kb.kb_wipe("vi", 1).inline_keyboard)
    data += collect_buttons(kb.kb_wipe("vi", 2).inline_keyboard)
    data += collect_buttons(kb.kb_feedback("vi").inline_keyboard)
    data += collect_buttons(kb.kb_group_list("vi", [{"chat_id": -100123, "title": "Nhóm test"}]).inline_keyboard)
    data += collect_buttons(kb.kb_group_card("vi", -100123, 0).inline_keyboard)
    data += collect_buttons(kb.kb_back("vi").inline_keyboard)
    # bộ công cụ
    data += collect_buttons(tui.kb_home("vi").keyboard)
    data += collect_buttons(tui.kb_group("vi", "A", []).keyboard)
    data += collect_buttons(tui.kb_lang("vi").keyboard)
    data += collect_buttons(tui.kb_cancel("vi", "pdf").keyboard)
    return data


async def main():
    app = build_app()
    await patch_bot(app)

    print("\n[1] Bấm mọi nút trong menu chính + bộ công cụ")
    seen = set()
    for data in all_main_buttons():
        if data in seen:
            continue
        seen.add(data)
        before = len(calls)
        try:
            await dispatch_callback(app, data)
        except Exception:
            problems.append(f"nút {data} ném lỗi:\n{traceback.format_exc()}")
            continue
        produced = len(calls) - before
        if produced == 0 and data != "noop":
            problems.append(f"nút {data} không phản hồi gì (không gửi/sửa/trả lời)")
        else:
            _ok(f"{data:<28} → {produced} phản hồi")

    print("\n[2] Luồng cần dữ liệu: nạp điểm, nhóm, admin duyệt")
    # tạo user + nhóm + đơn nạp để các màn hình có nội dung thật
    from telegram import User
    u = User.de_json({"id": USER_ID, "is_bot": False, "first_name": "Tester",
                      "username": "tester", "language_code": "vi"}, app.bot)
    db.ensure_user(u)
    db.add_points(USER_ID, 5000)
    db.upsert_group(-100123, "Nhóm test", USER_ID)
    pkg = config.TOPUP_PACKAGES[0]
    try:
        tid = db.topup_create(USER_ID, pkg["id"], pkg["amount"], pkg["points"])
    except Exception:
        tid = 1
    extra = [f"top:req:{pkg['id']}", f"top:ok:{tid}", f"top:no:{tid}",
             "grp:-100123", "grp:toggle:-100123", "grp:set:-100123:welcome",
             "grp:set:-100123:rules", "grp:set:-100123:banwords",
             "act:daily:claim", "act:newchat", "act:wipe:2", "act:wipe:go",
             "act:fb:write", "m:close", "noop"]
    for data in extra:
        before = len(calls)
        try:
            await dispatch_callback(app, data)
            await dispatch_callback(app, data, uid=ADMIN_ID)
        except Exception:
            problems.append(f"nút {data} ném lỗi:\n{traceback.format_exc()}")
            continue
        produced = len(calls) - before
        if produced == 0 and data != "noop":
            problems.append(f"nút {data} không phản hồi gì")
        else:
            _ok(f"{data:<28} → {produced} phản hồi")

    print("\n[3] Chế độ chờ nhập: góp ý + sửa cài đặt nhóm")
    for text, note in [("Test góp ý: nút nạp điểm bị treo", "góp ý"),
                       ("Chào mọi người!", "welcome"),
                       ("Không spam nhé", "rules"),
                       ("scam, lừa đảo", "banwords")]:
        from handlers import states, screens
        kind = {"góp ý": "fb:write", "welcome": "grp:welcome:-100123",
                "rules": "grp:rules:-100123", "banwords": "grp:banwords:-100123"}[note]
        db.set_state(USER_ID, kind)
        before = len(calls)
        try:
            await dispatch_text(app, text)
        except Exception:
            problems.append(f"nhập {note} ném lỗi:\n{traceback.format_exc()}")
            continue
        produced = len(calls) - before
        if produced == 0:
            problems.append(f"nhập {note} không phản hồi")
        else:
            _ok(f"{note:<10} → {produced} phản hồi")

    print("\n[4] Cầu nối bộ công cụ (nút 🛠 Công cụ, nhận file, /tools)")
    from crazybot_tools.ptb_bridge import CrazyBotPTBAdapter
    adapter = app.bot_data["ct_kit"].bot
    # nút m:tools
    before = len(calls)
    await dispatch_callback(app, "m:tools")
    if len(calls) == before:
        problems.append("nút m:tools (🛠 Công cụ) không phản hồi")
    else:
        _ok("m:tools → mở bộ công cụ")

    # tin nhắn có ảnh khi tool đang chờ file
    kit = app.bot_data["ct_kit"]
    kit.set_state(type("T", (), {"chat": type("C", (), {"id": CHAT_ID}),
                                 "from_user": type("U", (), {"id": USER_ID})})(),
                  "img:resize", {})
    upd = Update.de_json({
        "update_id": 3,
        "message": {
            "message_id": 12, "date": 0,
            "chat": {"id": CHAT_ID, "type": "private"},
            "from": {"id": USER_ID, "is_bot": False, "first_name": "Tester"},
            "photo": [{"file_id": "AAA", "file_unique_id": "u1",
                       "width": 100, "height": 100, "file_size": 1000}],
        },
    }, app.bot)
    handled = False
    for h in app.handlers[0]:
        if isinstance(h, MessageHandler) and h.check_update(upd):
            from telegram.ext import CallbackContext
            try:
                await h.callback(upd, CallbackContext(app, chat_id=CHAT_ID, user_id=USER_ID))
            except ApplicationHandlerStop:
                pass
            handled = True
            break
    if not handled:
        problems.append("tin nhắn có ảnh không được chuyển cho bộ công cụ (thiếu handler media)")
    else:
        _ok("ảnh gửi tới → chuyển được vào bộ công cụ")

    print("\n[5] Nghiệp vụ: mời bạn · quà ngày · xoá dữ liệu · từ cấm · chống spam")

    def check(label, cond):
        if cond:
            _ok(label)
        else:
            problems.append(f"SAI: {label}")

    # 5.1 mời bạn: cả hai bên được cộng, không cộng hai lần
    inviter, invited = 2001, 2002
    for uid in (inviter, invited):
        db.ensure_user(User.de_json({"id": uid, "is_bot": False, "first_name": f"U{uid}",
                                     "language_code": "vi"}, app.bot))
    db.create_referral(invited, inviter)
    r1 = db.credit_referral(invited)
    r2 = db.credit_referral(invited)
    p_inviter = db.get_user(inviter)["points"]
    p_invited = db.get_user(invited)["points"]
    check(f"mời bạn: người mời +{p_inviter}, người được mời +{p_invited}",
          p_inviter == config.INVITE_REWARD_POINTS and p_invited == config.INVITE_REWARD_POINTS)
    check("mời bạn: không cộng thưởng 2 lần", r2 is None)
    st = db.invite_stats(inviter)
    check(f"mời bạn: thống kê đúng (đã mời {st['invited']}, hợp lệ {st['valid']})",
          st["invited"] >= 1 and st["valid"] >= 1)

    # 5.2 quà ngày: chỉ 1 lần / ngày
    daily_uid = 2003
    db.ensure_user(User.de_json({"id": daily_uid, "is_bot": False, "first_name": "D",
                                 "language_code": "vi"}, app.bot))
    ok1, added1 = db.claim_daily(daily_uid, config.DAILY_GIFT_POINTS)
    ok2, _ = db.claim_daily(daily_uid, config.DAILY_GIFT_POINTS)
    check("quà ngày: lần 2 bị chặn", ok1 and not ok2 and added1 == config.DAILY_GIFT_POINTS)

    # 5.3 xoá dữ liệu: giữ điểm, sạch lịch sử
    db.set_state(USER_ID, "fb:write")
    before_points = db.get_user(USER_ID)["points"]
    db.wipe_user(USER_ID)
    after = db.get_user(USER_ID)
    check("xoá dữ liệu: giữ nguyên điểm trong ví", after["points"] == before_points)
    check("xoá dữ liệu: sạch trạng thái chờ nhập", db.get_state(USER_ID) is None)
    check("xoá dữ liệu: không nhận lại được quà trong ngày", not db.can_claim_today(USER_ID))

    # 5.4 từ cấm: tin chứa từ cấm bị xoá
    db.set_group_field(-100123, "banwords", "scam,lừa đảo")
    calls.clear()
    await dispatch_text(app, "bán hàng lừa đảo đây", chat_type="group")
    check("từ cấm: tin vi phạm bị xoá", any(c[0] == "delete_message" for c in calls))

    # 5.5 chống spam: gửi dồn dập thì bị nhắc
    db.set_group_field(-100123, "antispam", 1)
    calls.clear()
    for i in range(config.GROUP_ANTISPAM_LIMIT + 2):
        await dispatch_text(app, f"tin {i}", chat_type="group")
    check("chống spam: có nhắc nhở khi gửi dồn dập",
          any("spam" in str(c[1]) or "spam" in str(c[2]) for c in calls) or
          any(c[0] == "delete_message" for c in calls))

    print("\n" + "=" * 60)
    if problems:
        print(f"❌ {len(problems)} vấn đề:")
        for p in problems:
            print("  ·", p)
    else:
        print("✅ Không phát hiện lỗi: mọi nút đều có phản hồi.")
    return len(problems)


if __name__ == "__main__":
    sys.exit(1 if asyncio.run(main()) else 0)
