import asyncio
импорт логирования
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from aiohttp import web
импорт из Telegram (
    Встроенная кнопка клавиатуры,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Обновить,
)
from telegram.ext import (
    Приложение,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    фильтры,
)

# ================ СОЗЛАМАЛАР (ТЎҒРИЛАНГАН) ================
BOT_TOKEN = "8857352132:AAEUI8ZP3Mh10eBXZz2vqQxcb0lY6a92e8s"
ADMIN_ID = 193007614
CHANNEL_ID = "@andijon_rulda"
CHANNEL_LINK = "https://t.me/andijon_rulda"
# ===========================================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ZAPRAVKA_DATA = {
    "Андижон ш.": [
        "Асака йўли мўлжали",
        "Боғишамол йўналиши",
        "Ўзбегим / Янги бозор тоон",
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
    "Хўжаобод/Олтинкўл": [
        "Хўжаобод/Олтинкўл йўналиши",
        «Бошқа заправка (Шу ҳудуд)»,
    ],
}

STATUS_OPTIONS = {
    "open_low": "🟢 ОЧИҚ (Навбат кам)",
    "open_high": "🟡 ОЧИҚ (Навбат кўп)",
    "закрыто": "🔴 ЁПИҚ / Газ йўқ",
}


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("⛽ Метан ҳолатини билиш")],
        [KeyboardButton("📢 Заправка ҳақида хабар бериш")],
        [KeyboardButton("🏢 Заправка новостей / Реклама учун")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def districts_keyboard() -> InlineKeyboardMarkup:
    строки = []
    districts = list(ZAPRAVKA_DATA.keys())
    for i in range(0, len(districts), 2):
        row = [InlineKeyboardButton(districts[i], callback_data=f"dist|{i}")]
        если i + 1 < len(districts):
            row.append(
                InlineKeyboardButton(districts[i + 1], callback_data=f"dist|{i+1}")
            )
        rows.append(row)
    return InlineKeyboardMarkup(rows)


def stations_keyboard(dist_idx: int) -> InlineKeyboardMarkup:
    districts = list(ZAPRAVKA_DATA.keys())
    dist_name = districts[dist_idx]
    stations = ZAPRAVKA_DATA[dist_name]
    строки = []
    for s_idx, name in enumerate(stations):
        rows.append(
            [InlineKeyboardButton(f"⛽ {name}", callback_data=f"stat|{dist_idx}|{s_idx}")]
        )
    rows.append([InlineKeyboardButton("⬅️ Туманларга қайтиш", callback_data="back_dist")])
    return InlineKeyboardMarkup(rows)


def status_keyboard(dist_idx: int, s_idx: int) -> InlineKeyboardMarkup:
    строки = [
        [
            Встроенная кнопка клавиатуры (
                STATUS_OPTIONS["open_low"],
                callback_data=f"st|{dist_idx}|{s_idx}|open_low",
            )
        ],
        [
            Встроенная кнопка клавиатуры (
                STATUS_OPTIONS["open_high"],
                callback_data=f"st|{dist_idx}|{s_idx}|open_high",
            )
        ],
        [
            Встроенная кнопка клавиатуры (
                STATUS_OPTIONS["closed"],
                callback_data=f"st|{dist_idx}|{s_idx}|closed",
            )
        ],
        [
            Встроенная кнопка клавиатуры (
                "⬅️ Заправка қайтиш", callback_data=f"dist|{dist_idx}"
            )
        ],
    ]
    return InlineKeyboardMarkup(rows)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.clear()
    текст = (
        "Ассалому алайкум! <b>Андижон Метан и Авто</b> ботига хуш келибсиз.\n\n"
        "Пастдаги тугмалардан керакли бўлимни танланг:"
    )
    await update.message.reply_text(
        текст, reply_markup=main_menu_keyboard(), parse_mode="HTML"
    )


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg or not msg.text:
        возврат

    текст = msg.text.strip()
    пользователь = msg.from_user

    if text == "⛽ Метан ҳолатини билиш":
        context.user_data.clear()
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("📢 Каналга ўтиш", url=CHANNEL_LINK)]]
        )
        await msg.reply_text(
            "Андижон метан заправкаларнинг сўнгги ҳолати ва навбатлар каналаимизда жойлаб борилади:",
            reply_markup=kb,
        )
        возврат

    if text == "📢 Заправка ҳақида хабар бериш":
        context.user_data.clear()
        await msg.reply_text(
            "Қайси туман ёки ҳудуддаги заправка ҳақида хабар бермоқчисиз?",
            reply_markup=districts_keyboard(),
        )
        возврат

    if text == "🏢 Заправка новостей / Реклама учун":
        context.user_data["mode"] = "partner_inquiry"
        await msg.reply_text(
            "Заправка иш вақти, акциялар, қулайликлар ёки рекламы/ҳамкорлик бўйича"
            "Хабарингизни шу эрга ёзиб юборинг. Админ сиз билан боғланади."
        )
        возврат

    if context.user_data.get("mode") == "partner_inquiry":
        context.user_data["mode"] = None
        username_str = f"@{user.username}" if user.username else "юзернейм йўқ"
        admin_text = (
            "🏢 <b>Янги мужожать (Заправка эгаси / Реклама):</b>\n"
            f"👤 Фойдаланувчи: {user.full_name} ({username_str})\n"
            f"🆔 ID: <code>{user.id}</code>\n\n"
            f"📝 Хабар:\n{text}"
        )
        await context.bot.send_message(
            chat_id=ADMIN_ID, text=admin_text, parse_mode="HTML"
        )
        await msg.reply_text(
            "Раҳмат! Мурожатингиз админга юборилди.",
            reply_markup=main_menu_keyboard(),
        )
        возврат

    await msg.reply_text(
        "Илтимос, пастдаги тугмалардан фойдаланнинг ёки /start ни босинг.",
        reply_markup=main_menu_keyboard(),
    )


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    пользователь = msg.from_user
    pending = context.user_data.get("pending_report")

    если ожидается и msg.photo:
        photo_file_id = msg.photo[-1].file_id
        pending["photo_id"] = photo_file_id
        context.user_data["pending_report"] = pending
        await send_report_to_admin(context, user, pending)
        context.user_data.pop("pending_report", None)
        await msg.reply_text(
            "Раҳмат! Расмли хабарингиз текширувга юборилди.",
            reply_markup=main_menu_keyboard(),
        )
    иначе:
        await msg.reply_text(
            «Аввал «📢 Заправка ҳақида хабар бериш» орқали туман, заправка ва ҳолатни танланг.",
            reply_markup=main_menu_keyboard(),
        )


async def send_report_to_admin(
    контекст: ContextTypes.DEFAULT_TYPE, пользователь, отчет: словарь
) -> Нет:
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
        "📥 <b>Янг заправка хабари:</b>\n"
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
                Встроенная кнопка клавиатуры (
                    " ✅ Каналга чиқариш", callback_data=f"pub|{report_id}"
                ),
                InlineKeyboardButton("❌ Рад этиш", callback_data=f"rej|{report_id}"),
            ]
        ]
    )

    Если report.get("photo_id"):
        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=report["photo_id"],
            caption=admin_caption,
            reply_markup=kb,
            parse_mode="HTML",
        )
    иначе:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=admin_caption,
            reply_markup=kb,
            parse_mode="HTML",
        )


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    если не запрос или не данные запроса:
        возврат
    await query.answer()
    data = query.data
    пользователь = запрос.from_user

    если data == "back_dist":
        await query.edit_message_text(
            "Қайси туман ёки ҳудуддаги заправка ҳақида хабар бермоқчисиз?",
            reply_markup=districts_keyboard(),
        )
        возврат

    Если data.startswith("dist|"):
        dist_idx = int(data.split("|")[1])
        dist_name = list(ZAPRAVKA_DATA.keys())[dist_idx]
        await query.edit_message_text(
            f"<b>{dist_name}</b> — исправлены адреса:",
            reply_markup=stations_keyboard(dist_idx),
            parse_mode="HTML",
        )
        возврат

    Если data.startswith("stat|"):
        _, d_str, s_str = data.split("|")
        dist_idx, s_idx = int(d_str), int(s_str)
        dist_name = list(ZAPRAVKA_DATA.keys())[dist_idx]
        station_name = ZAPRAVKA_DATA[dist_name][s_idx]
        await query.edit_message_text(
            f"📍 <b>{dist_name} — {station_name</b>\n\nҲозирги ҳолатни танланг:",
            reply_markup=status_keyboard(dist_idx, s_idx),
            parse_mode="HTML",
        )
        возврат

    Если data.startswith("st|"):
        _, d_str, s_str, status_key = data.split("|")
        dist_idx, s_idx = int(d_str), int(s_str)
        dist_name = list(ZAPRAVKA_DATA.keys())[dist_idx]
        station_name = ZAPRAVKA_DATA[dist_name][s_idx]

        report = {
            "district": dist_name,
            "станция": station_name,
            "status_key": status_key,
            "photo_id": Нет,
        }
        context.user_data["pending_report"] = report

        await query.edit_message_text(
            f"📍 <b>{dist_name} — {station_name}</b>\n"
            f"Ҳолат: <b>{STATUS_OPTIONS[status_key]}</b>\n\n"
            "Хабар юборилмоқда... (Хоҳласангиз, шу лаҳзада заправка расмини ҳам юборишингиз мумкин.)",
            parse_mode="HTML",
        )
        Ожидание отправки отчета администратору (context, user, report)
        context.user_data.pop("pending_report", None)
        возврат

    if data.startswith("pub|") or data.startswith("rej|"):
        если user.id != ADMIN_ID:
            await query.answer("Фақат админ тасдиқлай олади.", show_alert=True)
            возврат

        действие, report_id = data.split("|", 1)
        item = context.bot_data.get(report_id)
        если не элемент:
            await query.edit_message_reply_markup(reply_markup=None)
            возврат

        если action == "pub":
            Если item.get("photo_id"):
                await context.bot.send_photo(
                    chat_id=CHANNEL_ID,
                    photo=item["photo_id"],
                    caption=item["channel_post"],
                    parse_mode="HTML",
                )
            иначе:
                await context.bot.send_message(
                    chat_id=CHANNEL_ID,
                    text=item["channel_post"],
                    parse_mode="HTML",
                )

            попробуйте:
                await context.bot.send_message(
                    chat_id=item["sender_id"],
                    text=" ✅ Хабарингиз тасдиқланди в канал чиқарилди! Раҳмат!",
                )
            кроме исключения:
                пароль

            status_note = "\n\nвещество <b>КАНАЛГА ЧИҚАРИЛДИ</b>"
        иначе:
            status_note = "\n\n❌ <b>РАД ЭТИЛДИ</b>"

        context.bot_data.pop(report_id, None)
        если query.message.caption не равен None:
            await query.edit_message_caption(
                caption=query.message.caption + status_note, parse_mode="HTML"
            )
        иначе:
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
    сайт = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Проверка работоспособности HTTP запущена на порту %s", порт)

    tg_app = Application.builder().token(BOT_TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start_cmd))
    tg_app.add_handler(CallbackQueryHandler(callback_router))
    tg_app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    await tg_app.initialize()
    await tg_app.start()
    await tg_app.updater.start_polling(allowed_updates=Update.ALL_TYPES)
    logger.info("Бот ишга тушди...")

    попробуйте:
        while True:
            await asyncio.sleep(3600)
    наконец:
        await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()
        await runner.cleanup()


если __name__ == "__main__":
    asyncio.run(run_bot_and_server())
