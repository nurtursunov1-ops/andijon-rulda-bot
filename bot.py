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
    ReplyKeyboardRemove,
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

ANDIJON_REGIONS = [
    "Андижон ш.",
    "Хонобод ш.",
    "Андижон тумани",
    "Асака тумани",
    "Балиқчи тумани",
    "Бўстон тумани",
    "Булоқбоши тумани",
    "Избоскан тумани",
    "Жалақудуқ тумани",
    "Марҳамат тумани",
    "Олтинкўл тумани",
    "Пахтаобод тумани",
    "Қўрғонтепа тумани",
    "Шаҳрихон тумани",
    "Улуғнор тумани",
    "Хўжаобод тумани",
]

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


def location_input_keyboard() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("📍 Геолокацияни юбориш", request_location=True)],
        [KeyboardButton("⬅️ Асосий менюга қайтиш")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


def regions_keyboard() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(ANDIJON_REGIONS), 2):
        row = [
            InlineKeyboardButton(ANDIJON_REGIONS[i], callback_data=f"reg|{i}")
        ]
        if i + 1 < len(ANDIJON_REGIONS):
            row.append(
                InlineKeyboardButton(
                    ANDIJON_REGIONS[i + 1], callback_data=f"reg|{i + 1}"
                )
            )
        rows.append(row)
    return InlineKeyboardMarkup(rows)


def status_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                STATUS_OPTIONS["open_low"], callback_data="st|open_low"
            )
        ],
        [
            InlineKeyboardButton(
                STATUS_OPTIONS["open_high"], callback_data="st|open_high"
            )
        ],
        [
            InlineKeyboardButton(
                STATUS_OPTIONS["closed"], callback_data="st|closed"
            )
        ],
        [
            InlineKeyboardButton(
                "✏️ Манзилни ўзгартириш", callback_data="edit_addr"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Туман/шаҳарларга қайтиш", callback_data="back_reg"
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


async def prompt_address_step(
    update: Update, context: ContextTypes.DEFAULT_TYPE, region_name: str
) -> None:
    context.user_data["step"] = "waiting_address"
    context.user_data["report"] = {
        "district": region_name,
        "station_address": None,
        "geo_link": None,
        "status_key": None,
        "photo_id": None,
    }
    text = (
        f"📍 <b>{region_name}</b> танланди.\n\n"
        "Энди заправка <b>номини ва аниқ манзилини</b> (мўлжал, кўча ёки маҳаллани) "
        "ёзиб юборинг ёки <b>геолокация</b> юборинг:"
    )
    if update.callback_query:
        await update.callback_query.message.reply_text(
            text, reply_markup=location_input_keyboard(), parse_mode="HTML"
        )
    elif update.message:
        await update.message.reply_text(
            text, reply_markup=location_input_keyboard(), parse_mode="HTML"
        )


async def prompt_status_step(
    message, context: ContextTypes.DEFAULT_TYPE
) -> None:
    report = context.user_data.get("report") or {}
    region_name = report.get("district", "")
    addr_text = report.get("station_address") or ""
    geo_link = report.get("geo_link")

    if addr_text and geo_link:
        display_addr = f'{addr_text} (<a href="{geo_link}">Геолокация</a>)'
    elif geo_link:
        display_addr = f'<a href="{geo_link}">Геолокация юборилди</a>'
    else:
        display_addr = addr_text

    context.user_data["step"] = "waiting_status"
    text = (
        "📍 <b>Манзил аниқланди:</b>\n"
        f"Ҳудуд: <b>{region_name}</b>\n"
        f"Заправка / Манзил: <b>{display_addr}</b>\n\n"
        "<b>Ҳозирги ҳолатни танланг:</b>"
    )
    await message.reply_text(
        text, reply_markup=status_keyboard(), parse_mode="HTML"
    )


async def location_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg or not msg.location:
        return

    if context.user_data.get("step") != "waiting_address":
        await msg.reply_text(
            'Аввал "📢 Заправка ҳақида хабар бериш" орқали туман ёки шаҳарни танланг.',
            reply_markup=main_menu_keyboard(),
        )
        return

    lat = msg.location.latitude
    lon = msg.location.longitude
    geo_url = f"https://maps.google.com/?q={lat},{lon}"

    report = context.user_data.setdefault("report", {})
    report["geo_link"] = geo_url
    if not report.get("station_address"):
        report["station_address"] = f"Координат: {lat:.5f}, {lon:.5f}"

    await msg.reply_text(
        "✅ Геолокация қабул қилинди.", reply_markup=main_menu_keyboard()
    )
    await prompt_status_step(msg, context)


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg or not msg.text:
        return

    text = msg.text.strip()
    user = msg.from_user

    if text == "⬅️ Асосий менюга қайтиш":
        context.user_data.clear()
        await msg.reply_text(
            "Асосий менюга қайтдингиз:", reply_markup=main_menu_keyboard()
        )
        return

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
            "Қайси туман ёки шаҳардаги метан заправка ҳақида хабар бермоқчисиз? Керакли ҳудудни танланг:",
            reply_markup=regions_keyboard(),
        )
        return

    if text == "🏢 Заправка эгалари / Реклама учун":
        context.user_data.clear()
        context.user_data["step"] = "partner_inquiry"
        await msg.reply_text(
            "Заправка иш вақти, акциялар, қулайликлар ёки реклама/ҳамкорлик бўйича "
            "хабарингизни шу ерга ёзиб юборинг. Админ сиз билан боғланади."
        )
        return

    if context.user_data.get("step") == "partner_inquiry":
        context.user_data.clear()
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

    if context.user_data.get("step") == "waiting_address":
        if len(text) < 4:
            await msg.reply_text(
                "Илтимос, заправка <b>номини ва аниқ манзилини</b> батафсилроқ ёзинг "
                "ёки <b>геолокация</b> юборинг, токи ҳайдовчилар адашмасин.",
                reply_markup=location_input_keyboard(),
                parse_mode="HTML",
            )
            return

        report = context.user_data.setdefault("report", {})
        report["station_address"] = text
        await msg.reply_text(
            "✅ Манзил қабул қилинди.", reply_markup=main_menu_keyboard()
        )
        await prompt_status_step(msg, context)
        return

    await msg.reply_text(
        "Илтимос, пастдаги тугмалардан фойдаланинг ёки /start ни босинг.",
        reply_markup=main_menu_keyboard(),
    )


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = msg.from_user
    last_report_id = context.user_data.get("last_report_id")

    if last_report_id and msg.photo:
        item = context.bot_data.get(last_report_id)
        if item:
            photo_file_id = msg.photo[-1].file_id
            item["photo_id"] = photo_file_id
            context.user_data.pop("last_report_id", None)
            await _deliver_to_admin(context, user, item, report_id=last_report_id)
            await msg.reply_text(
                "Раҳмат! Расм ҳам хабарга қўшилди ва админга юборилди.",
                reply_markup=main_menu_keyboard(),
            )
            return

    await msg.reply_text(
        'Аввал "📢 Заправка ҳақида хабар бериш" орқали туман/шаҳар, манзил ва ҳолатни танланг.',
        reply_markup=main_menu_keyboard(),
    )


async def _deliver_to_admin(
    context: ContextTypes.DEFAULT_TYPE, user, item: dict, report_id: str
) -> None:
    username_str = f"@{user.username}" if user.username else "юзернейм йўқ"
    admin_caption = (
        "📥 <b>Янги заправка хабари:</b>\n"
        f"👤 Юборувчи: {user.full_name} ({username_str})\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"🖼 Расм: {'Бор ✅' if item.get('photo_id') else 'Йўқ'}\n\n"
        "<b>Каналга чиқадиган кўриниш:</b>\n"
        f"{item['channel_post']}"
    )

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

    if item.get("photo_id"):
        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=item["photo_id"],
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


async def send_report_to_admin(
    context: ContextTypes.DEFAULT_TYPE, user, report: dict
) -> str:
    now_str = datetime.now(ZoneInfo("Asia/Tashkent")).strftime("%H:%M")
    status_label = STATUS_OPTIONS[report["status_key"]]
    addr_text = report.get("station_address") or "Манзил кўрсатилмаган"
    geo_link = report.get("geo_link")

    if geo_link:
        place_line = f'📍 <b>Жой:</b> {report["district"]} — {addr_text} (<a href="{geo_link}">Харита</a>)'
    else:
        place_line = f'📍 <b>Жой:</b> {report["district"]} — {addr_text}'

    channel_post = (
        f"<b>{status_label}</b>\n"
        f"{place_line}\n"
        f"🕒 <b>Вақт:</b> {now_str}\n\n"
        f"📢 Хабар бериш: @{context.bot.username}\n"
        f"👉 Канал: {CHANNEL_LINK}"
    )

    report_id = f"{
