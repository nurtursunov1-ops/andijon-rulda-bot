import asyncio
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from aiohttp import web
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ================= СОЗЛАМАЛАР =================
BOT_TOKEN = "8857352132:AAEUI8ZP3Mh10eBXZz2vqQxcb0lY6a92e8s"
ADMIN_ID = 193007614
CHANNEL_ID = "@andijon_rulda"
CHANNEL_LINK = "https://t.me/andijon_rulda"
# ==============================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ZAPRAVKA_DATA = {
    "Андижон ш.": [
        "Асака йўли мўлжали",
        "Боғишамол йўналиши",
        "Ўзбегим / Янги бозор томон",
        "Бошқа заправка (Андижон ш.)",
    ],
    "Асака": [
        "Асака марказий йўл",
        "Асака айланма йўл",
        "Бошқа заправка (Асака)",
    ],
    "Шаҳрихон": [
        "Шаҳрихон асосий йўл",
        "Бошқа заправка (Шаҳрихон)",
    ],
    "Балиқчи": [
        "Балиқчи йўналиши",
        "Бошқа заправка (Балиқчи)",
    ],
    "Хўжаобод / Олтинкўл": [
        "Хўжаобод / Олтинкўл йўналиши",
        "Бошқа заправка (Шу ҳудуд)",
    ],
}

STATUS_OPTIONS = {
    "open_low": "🟢 ОЧИҚ (Навбат кам)",
    "open_high": "🟡 ОЧИҚ (Навбат кўп)",
    "closed": "🔴 ЁПИҚ / Газ йўқ",
}


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("⛽ Метан ҳолатини билиш")],
        [KeyboardButton("📢 Заправка ҳақида хабар бериш")],
        [KeyboardButton("🏢 Заправка эгалари / Реклама учун")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def districts_keyboard() -> InlineKeyboardMarkup:
    rows = []
    districts = list(ZAPRAVKA_DATA.keys())
    for i in range(0, len(districts), 2):
        row = [InlineKeyboardButton(districts[i], callback_data=f"dist|{i}")]
        if i + 1 < len(districts):
            row.append(
                InlineKeyboardButton(districts[i + 1], callback_data=f"dist|{i+1}")
            )
        rows.append(row)
    return InlineKeyboardMarkup(rows)


def stations_keyboard(dist_idx: int) -> InlineKeyboardMarkup:
    districts = list(ZAPRAVKA_DATA.keys())
    dist_name = districts[dist_idx]
    stations = ZAPRAVKA_DATA[dist_name]
    rows = []
    for s_idx, name in enumerate(stations):
        rows.append(
            [InlineKeyboardButton(f"⛽ {name}", callback_data=f"stat|{dist_idx}|{s_idx}")]
        )
    rows.append([InlineKeyboardButton("⬅️ Туманларга қайтиш", callback_data="back_dist")])
    return InlineKeyboardMarkup(rows)


def status_keyboard(dist_idx: int, s_idx: int) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                STATUS_OPTIONS["open_low"],
                callback_data=f"st|{dist_idx}|{s_idx}|open_low",
            )
        ],
        [
            InlineKeyboardButton(
                STATUS_OPTIONS["open_high"],
                callback_data=f"st|{dist_idx}|{s_idx}|open_high",
            )
        ],
        [
            InlineKeyboardButton(
                STATUS_OPTIONS["closed"],
                callback_data=f"st|{dist_idx}|{s_idx}|closed",
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Заправкаларга қайтиш", callback_data=f"dist|{dist_idx}"
            )
        ],
    ]
    return InlineKeyboardMarkup(rows)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.clear()
    text = (
        "Ассалому алайкум! <b>Андижон Метан & Авто</b> ботига хуш келибсиз.\n\n"
        "Пастдаги тугмалардан керакли бўлимни танланг:"
    )
    await update.message.reply_text(
        text, reply_markup=main_menu_keyboard(), parse_mode="HTML"
    )


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg or not msg.text:
        return

    text = msg.text.strip()
    user = msg.from_user

    if text == "⛽ Метан ҳолатини билиш":
        context.user_data.clear()
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("📢 Каналга ўтиш", url=CHANNEL_LINK)]]
        )
        await msg.reply_text(
            "Андижон метан заправкаларнинг сўнгги ҳолати ва навбатлар каналимизда жойлаб борилади:",
            reply_markup=kb,
        )
        return

    if text == "📢 Заправка ҳақида хабар бериш":
        context.user_data.clear()
        await msg.reply_text(
            "Қайси туман ёки ҳудуддаги заправка ҳақида хабар бермоқчисиз?",
            reply_markup=districts_keyboard(),
        )
        return

    if text == "🏢 Заправка эгалари / Реклама учун":
        context.user_data["mode"] = "partner_inquiry"
        await msg.reply_text(
            "Заправка иш вақти, акциялар, қулайликлар ёки реклама/ҳамкорлик бўйича "
            "хабарингизни шу ерга ёзиб юборинг. Админ сиз билан боғланади."
        )
        return

    if context.user_data.get("mode") == "partner_inquiry":
        context.user_data["mode"] = None
        username_str = f"@{user.username}" if user.username else "юзернейм йўқ"
        admin_text = (
            "🏢 <b>Янги мурожаат (Заправка эгаси / Реклама):</b>\n"
            f"👤 Фойдаланувчи: {user.full_name} ({username_str})\n"
            f"🆔 ID: <code>{user.id}</code>\n\n"
            f"📝 Хабар:\n{text}"
        )
        await context.bot.send_message(
            chat_id=ADMIN_ID, text=admin_text, parse_mode="HTML"
        )
        await msg.reply_text(
            "Раҳмат! Мурожаатингиз админга юборилди.",
            reply_markup=main_menu_keyboard(),
        )
        return

    await msg.reply_text(
        "Илтимос, пастдаги тугмалардан фойдаланинг ёки /start ни босинг.",
        reply_markup=main_menu_keyboard(),
    )


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = msg.from_user
    pending = context.user_data.get("pending_report")

    if pending and msg.photo:
        photo_file_id = msg.photo[-1].file_id
        pending["photo_id"] = photo_file_id
        context.user_data["pending_report"] = pending
        await send_report_to_admin(context, user, pending)
        context.user_data.pop("pending_report", None)
        await msg.reply_text(
            "Раҳмат! Расмли хабарингиз текширувга юборилди.",
            reply_markup=main_menu_keyboard(),
        )
    else:
        await msg.reply_text(
            'Аввал "📢 Заправка ҳақида хабар бериш" орқали туман, заправка ва ҳолатни танланг.',
            reply_markup=main_menu_keyboard(),
        )


async def send_report_to_admin(
    context: ContextTypes.DEFAULT_TYPE, user, report: dict
) -> None:
    now_str = datetime.now(ZoneInfo("Asia/Tashkent")).strftime("%H:%M")
    status_label = STATUS_OPTIONS[report["status_key"]]
    username_str = f"@{user.username}" if user.username else "юзернейм йўқ"

    channel_post = (
        f"<b>{status_label}</b>\n"
        f"📍 <b>Жой:</b> {report['district']} — {report['station']}\n"
        f"🕒 <b>Вақт:</b> {now_str}\n\n"
        f"📢 Хабар бериш: @{context.bot.username}\n"
        f"👉 Канал: {CHANNEL_LINK}"
    )

    admin_caption = (
        "📥 <b>Янги заправка хабари:</b>\n"
        f"👤 Юборувчи: {user.full_name} ({username_str})\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"🖼 Расм: {'Бор ✅' if report.get('photo_id') else 'Йўқ'}\n\n"
        "<b>Каналга чиқадиган кўриниш:</b>\n"
        f"{channel_post}"
    )

    report_id = f"{user.id}_{now_str}_{report['station'][:10]}"
    context.bot_data[report_id] = {
        "channel_post": channel_post,
        "photo_id": report.get("photo_id"),
        "sender_id": user.id,
    }

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ Каналга чиқариш", callback_data=f"pub|{report_id}"
                ),
                InlineKeyboardButton("❌ Рад этиш", callback_data=f"rej|{report_id}"),
            ]
        ]
    )

    if report.get("photo_id"):
        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=report["photo_id"],
            caption=admin_caption,
            reply_markup=kb,
            parse_mode="HTML",
        )
    else:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=admin_caption,
            reply_markup=kb,
            parse_mode="HTML",
        )


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()
    data = query.data
    user = query.from_user

    if data == "back_dist":
        await query.edit_message_text(
            "Қайси туман ёки ҳудуддаги заправка ҳақида хабар бермоқчисиз?",
            reply_markup=districts_keyboard(),
        )
        return

    if data.startswith("dist|"):
        dist_idx = int(data.split("|")[1])
        dist_name = list(ZAPRAVKA_DATA.keys())[dist_idx]
        await query.edit_message_text(
            f"<b>{dist_name}</b> — заправкани танланг:",
            reply_markup=stations_keyboard(dist_idx),
            parse_mode="HTML",
        )
        return

    if data.startswith("stat|"):
        _, d_str, s_str = data.split("|")
        dist_idx, s_idx = int(d_str), int(s_str)
        dist_name = list(ZAPRAVKA_DATA.keys())[dist_idx]
        station_name = ZAPRAVKA_DATA[dist_name][s_idx]
        await query.edit_message_text(
            f"📍 <b>{dist_name} — {station_name}</b>\n\nҲозирги ҳолатни танланг:",
            reply_markup=status_keyboard(dist_idx, s_idx),
            parse_mode="HTML",
        )
        return

    if data.startswith("st|"):
        _, d_str, s_str, status_key = data.split("|")
        dist_idx, s_idx = int(d_str), int(s_str)
        dist_name = list(ZAPRAVKA_DATA.keys())[dist_idx]
        station_name = ZAPRAVKA_DATA[dist_name][s_idx]

        report = {
            "district": dist_name,
            "station": station_name,
            "status_key": status_key,
            "photo_id": None,
        }
        context.user_data["pending_report"] = report

        await query.edit_message_text(
            f"📍 <b>{dist_name} — {station_name}</b>\n"
            f"Ҳолат: <b>{STATUS_OPTIONS[status_key]}</b>\n\n"
            "Хабар юборилмоқда... (Хоҳласангиз, шу лаҳзада заправка расмини ҳам юборишингиз мумкин.)",
            parse_mode="HTML",
        )
        await send_report_to_admin(context, user, report)
        context.user_data.pop("pending_report", None)
        return

    if data.startswith("pub|") or data.startswith("rej|"):
        if user.id != ADMIN_ID:
            await query.answer("Фақат админ тасдиқлай олади.", show_alert=True)
            return

        action, report_id = data.split("|", 1)
        item = context.bot_data.get(report_id)
        if not item:
            await query.edit_message_reply_markup(reply_markup=None)
            return

        if action == "pub":
            if item.get("photo_id"):
                await context.bot.send_photo(
                    chat_id=CHANNEL_ID,
                    photo=item["photo_id"],
                    caption=item["channel_post"],
                    parse_mode="HTML",
                )
            else:
                await context.bot.send_message(
                    chat_id=CHANNEL_ID,
                    text=item["channel_post"],
                    parse_mode="HTML",
                )

            try:
                await context.bot.send_message(
                    chat_id=item["sender_id"],
                    text="✅ Хабарингиз тасдиқланди ва каналга чиқарилди! Раҳмат!",
                )
            except Exception:
                pass

            status_note = "\n\n✅ <b>КАНАЛГА ЧИҚАРИЛДИ</b>"
        else:
            status_note = "\n\n❌ <b>РАД ЭТИЛДИ</b>"

        context.bot_data.pop(report_id, None)
        if query.message.caption is not None:
            await query.edit_message_caption(
                caption=query.message.caption + status_note, parse_mode="HTML"
            )
        else:
            await query.edit_message_text(
                text=query.message.text + status_note, parse_mode="HTML"
            )


async def healthcheck(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def run_bot_and_server() -> None:
    port = int(os.environ.get("PORT", "10000"))

    web_app = web.Application()
    web_app.router.add_get("/", healthcheck)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("HTTP healthcheck запущен на порту %s", port)

    tg_app = Application.builder().token(BOT_TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start_cmd))
    tg_app.add_handler(CallbackQueryHandler(callback_router))
    tg_app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    await tg_app.initialize()
    await tg_app.start()
    await tg_app.updater.start_polling(allowed_updates=Update.ALL_TYPES)
    logger.info("Бот ишга тушди...")

    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run_bot_and_server())
