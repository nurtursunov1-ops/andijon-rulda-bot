import asyncio
import json
import logging
import os
import tempfile
import time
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
AUTO_PUBLISH_THRESHOLD = 3
POST_TTL_SECONDS = 24 * 3600  # 24 соатдан кейин заправка хабарларини ўчириш
STATE_FILE = "bot_state.json"
# ==============================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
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

CONFIRM_WORDS = (
    "тасдиқ",
    "тўғри",
    "раст",
    "очиқ",
    "бор",
    "подтверж",
    "верно",
    "да",
    "+",
)
REJECT_WORDS = (
    "ёлғон",
    "нотўғри",
    "ёпиқ",
    "газ йўқ",
    "йўқ",
    "фейк",
    "нет",
    "неверно",
    "-",
)

STATE_LOCK = asyncio.Lock()


def default_state() -> dict:
    return {
        "users": {},             # str(user_id) -> {"approved": int, "points": int, "name": str}
        "posts": {},             # str(channel_msg_id) -> {"author_id": int, "confirm": int, "reject": int}
        "pending": {},           # report_id -> dict
        "auto_delete_posts": {}, # str(channel_msg_id) -> {"expire_at": float}
    }


def load_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return default_state()
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        base = default_state()
        if isinstance(data, dict):
            base.update(data)
        return base
    except Exception as exc:
        logger.warning("Не удалось прочитать %s: %s", STATE_FILE, exc)
        return default_state()


def save_state_sync(state: dict) -> None:
    folder = os.path.dirname(os.path.abspath(STATE_FILE))
    os.makedirs(folder, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=folder, prefix=".state_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, STATE_FILE)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


async def persist_state(context: ContextTypes.DEFAULT_TYPE) -> None:
    state = context.bot_data.setdefault("persistent_state", load_state())
    async with STATE_LOCK:
        await asyncio.to_thread(save_state_sync, state)


def get_user_record(state: dict, user) -> dict:
    uid = str(user.id)
    users = state.setdefault("users", {})
    rec = users.get(uid)
    if not rec:
        rec = {"approved": 0, "points": 0, "name": user.full_name}
        users[uid] = rec
    else:
        rec["name"] = user.full_name
    return rec


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton("⛽ Метан ҳолатини билиш")],
        [KeyboardButton("📢 Заправка ҳақида хабар бериш")],
        [KeyboardButton("🏆 Менинг рейтингим / Балларим")],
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
    total = len(ANDIJON_REGIONS)
    idx = 0
    while idx < total:
        row = [
            InlineKeyboardButton(ANDIJON_REGIONS[idx], callback_data="reg|" + str(idx))
        ]
        if idx + 1 < total:
            row.append(
                InlineKeyboardButton(
                    ANDIJON_REGIONS[idx + 1], callback_data="reg|" + str(idx + 1)
                )
            )
        rows.append(row)
        idx += 2
    return InlineKeyboardMarkup(rows)


def status_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(STATUS_OPTIONS["open_low"], callback_data="st|open_low")],
        [InlineKeyboardButton(STATUS_OPTIONS["open_high"], callback_data="st|open_high")],
        [InlineKeyboardButton(STATUS_OPTIONS["closed"], callback_data="st|closed")],
        [InlineKeyboardButton("✏️ Манзилни ўзгартириш", callback_data="edit_addr")],
        [InlineKeyboardButton("⬅️ Туман/шаҳарларга қайтиш", callback_data="back_reg")],
    ]
    return InlineKeyboardMarkup(rows)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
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
        "📍 <b>" + region_name + "</b> танланди.\n\n"
        "Энди заправка <b>номини ва аниқ манзилини</b> (мўлжал, кўча ёки маҳаллани) "
        "ёзиб юборинг ёки <b>геолокация</b> юборинг:"
    )
    target_msg = (
        update.callback_query.message if update.callback_query else update.message
    )
    if target_msg:
        await target_msg.reply_text(
            text, reply_markup=location_input_keyboard(), parse_mode="HTML"
        )


def build_display_address(report: dict) -> str:
    addr_text = report.get("station_address") or ""
    geo_link = report.get("geo_link")
    if addr_text and geo_link:
        return addr_text + ' (<a href="' + geo_link + '">Геолокация</a>)'
    if geo_link:
        return '<a href="' + geo_link + '">Геолокация юборилди</a>'
    return addr_text


async def prompt_status_step(message, context: ContextTypes.DEFAULT_TYPE) -> None:
    report = context.user_data.get("report") or {}
    region_name = report.get("district", "")
    display_addr = build_display_address(report)
    context.user_data["step"] = "waiting_status"
    text = (
        "📍 <b>Манзил аниқланди:</b>\n"
        "Ҳудуд: <b>" + region_name + "</b>\n"
        "Заправка / Манзил: <b>" + display_addr + "</b>\n\n"
        "<b>Ҳозирги ҳолатни танланг:</b>"
    )
    await message.reply_text(text, reply_markup=status_keyboard(), parse_mode="HTML")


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
    geo_url = "https://maps.google.com/?q=" + str(lat) + "," + str(lon)

    report = context.user_data.setdefault("report", {})
    report["geo_link"] = geo_url
    if not report.get("station_address"):
        report["station_address"] = (
            "Координат: " + format(lat, ".5f") + ", " + format(lon, ".5f")
        )

    await msg.reply_text(
        "✅ Геолокация қабул қилинди.", reply_markup=main_menu_keyboard()
    )
    await prompt_status_step(msg, context)


async def publish_report_to_channel(
    context: ContextTypes.DEFAULT_TYPE, item: dict, auto_mode: bool = False
) -> int | None:
    if item.get("photo_id"):
        sent = await context.bot.send_photo(
            chat_id=CHANNEL_ID,
            photo=item["photo_id"],
            caption=item["channel_post"],
            parse_mode="HTML",
        )
    else:
        sent = await context.bot.send_message(
            chat_id=CHANNEL_ID,
            text=item["channel_post"],
            parse_mode="HTML",
        )

    state = context.bot_data.setdefault("persistent_state", load_state())
    posts = state.setdefault("posts", {})
    posts[str(sent.message_id)] = {
        "author_id": item["sender_id"],
        "confirm": 0,
        "reject": 0,
    }

    auto_del = state.setdefault("auto_delete_posts", {})
    auto_del[str(sent.message_id)] = {
        "expire_at": time.time() + POST_TTL_SECONDS
    }

    uid = str(item["sender_id"])
    users = state.setdefault("users", {})
    rec = users.setdefault(uid, {"approved": 0, "points": 0, "name": ""})
    rec["approved"] = int(rec.get("approved", 0)) + 1
    rec["points"] = int(rec.get("points", 0)) + 10
    await persist_state(context)

    try:
        if auto_mode:
            await context.bot.send_message(
                chat_id=item["sender_id"],
                text=(
                    "⚡️ Сиз ишончли хабарчи сифатида тасдиқлангансиз — "
                    "хабарингиз автоматик каналга чиқарилди! (+10 балл)\n"
                    "⏳ Хабар 24 соатдан сўнг автоматик ўчирилади."
                ),
            )
        else:
            await context.bot.send_message(
                chat_id=item["sender_id"],
                text=(
                    "✅ Хабарингиз тасдиқланди ва каналга чиқарилди! (+10 балл) Раҳмат!\n"
                    "⏳ Хабар 24 соатдан сўнг автоматик ўчирилади."
                ),
            )
    except Exception:
        pass

    return sent.message_id


async def cleanup_expired_posts_loop(tg_app: Application) -> None:
    while True:
        try:
            await asyncio.sleep(60)
            state = tg_app.bot_data.get("persistent_state")
            if not isinstance(state, dict):
                continue

            auto_del = state.get("auto_delete_posts")
            if not isinstance(auto_del, dict) or not auto_del:
                continue

            now_ts = time.time()
            expired_ids = [
                msg_id
                for msg_id, info in auto_del.items()
                if isinstance(info, dict) and float(info.get("expire_at", 0)) <= now_ts
            ]

            if not expired_ids:
                continue

            changed = False
            for msg_id in expired_ids:
                try:
                    await tg_app.bot.delete_message(
                        chat_id=CHANNEL_ID, message_id=int(msg_id)
                    )
                    logger.info("Удалён пост %s из канала %s по истечении 24ч", msg_id, CHANNEL_ID)
                except Exception as exc:
                    logger.debug("Не удалось удалить пост %s: %s", msg_id, exc)
                auto_del.pop(msg_id, None)
                changed = True

            if changed:
                async with STATE_LOCK:
                    await asyncio.to_thread(save_state_sync, state)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Ошибка в цикле автоудаления постов: %s", exc)


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    if not msg or not msg.text:
        return

    if msg.chat.type != "private":
        await handle_discussion_comment(update, context)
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

    if text == "🏆 Менинг рейтингим / Балларим":
        state = context.bot_data.setdefault("persistent_state", load_state())
        rec = get_user_record(state, user)
        trusted = rec["approved"] >= AUTO_PUBLISH_THRESHOLD
        status_txt = (
            "⚡️ Ишончли хабарчи (авто-чиқариш ёқилган)"
            if trusted
            else "⏳ Авто-чиқаришгача: "
            + str(max(0, AUTO_PUBLISH_THRESHOLD - rec["approved"]))
            + " та тасдиқланган хабар"
        )
        await msg.reply_text(
            "🏆 <b>Сизнинг натижангиз:</b>\n"
            "• Тасдиқланган хабарлар: <b>" + str(rec["approved"]) + "</b>\n"
            "• Баллар (рағбатлантириш учун): <b>" + str(rec["points"]) + "</b>\n"
            "• Мақом: <b>" + status_txt + "</b>",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML",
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
        username_str = "@" + user.username if user.username else "юзернейм йўқ"
        admin_text = (
            "🏢 <b>Янги мурожаат (Заправка эгаси / Реклама):</b>\n"
            "👤 Фойдаланувчи: " + user.full_name + " (" + username_str + ")\n"
            "🆔 ID: <code>" + str(user.id) + "</code>\n\n"
            "📝 Хабар:\n" + text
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


async def handle_discussion_comment(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    msg = update.message
    if not msg or not msg.text or not msg.reply_to_message:
        return

    replied = msg.reply_to_message
    channel_post_id = getattr(replied, "forward_from_message_id", None)
    if not channel_post_id:
        return

    state = context.bot_data.setdefault("persistent_state", load_state())
    post_rec = state.setdefault("posts", {}).get(str(channel_post_id))
    if not post_rec:
        return

    lower_txt = msg.text.strip().lower()
    is_confirm = any(w in lower_txt for w in CONFIRM_WORDS)
    is_reject = any(w in lower_txt for w in REJECT_WORDS)

    if is_confirm and not is_reject:
        post_rec["confirm"] = int(post_rec.get("confirm", 0)) + 1
        author_rec = state.setdefault("users", {}).get(str(post_rec["author_id"]))
        if author_rec:
            author_rec["points"] = int(author_rec.get("points", 0)) + 2
        await persist_state(context)
    elif is_reject and not is_confirm:
        post_rec["reject"] = int(post_rec.get("reject", 0)) + 1
        author_rec = state.setdefault("users", {}).get(str(post_rec["author_id"]))
        if author_rec:
            author_rec["points"] = max(0, int(author_rec.get("points", 0)) - 2)
        await persist_state(context)


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = msg.from_user
    last_report_id = context.user_data.get("last_report_id")

    if last_report_id and msg.photo:
        state = context.bot_data.setdefault("persistent_state", load_state())
        item = state.setdefault("pending", {}).get(last_report_id)
        if item:
            photo_file_id = msg.photo[-1].file_id
            item["photo_id"] = photo_file_id
            context.user_data.pop("last_report_id", None)
            await persist_state(context)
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
    username_str = "@" + user.username if user.username else "юзернейм йўқ"
    photo_status = "Бор ✅" if item.get("photo_id") else "Йўқ"
    state = context.bot_data.setdefault("persistent_state", load_state())
    approved_cnt = int(
        state.setdefault("users", {}).get(str(user.id), {}).get("approved", 0)
    )

    admin_caption = (
        "📥 <b>Янги заправка хабари:</b>\n"
        "👤 Юборувчи: " + user.full_name + " (" + username_str + ")\n"
        "🆔 ID: <code>" + str(user.id) + "</code>\n"
        "✅ Тасдиқланган хабарлари: <b>" + str(approved_cnt) + "</b>\n"
        "🖼 Расм: " + photo_status + "\n\n"
        "<b>Каналга чиқадиган кўриниш:</b>\n"
        + item["channel_post"]
    )

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Каналга чиқариш", callback_data="pub|" + report_id),
                InlineKeyboardButton("❌ Рад этиш", callback_data="rej|" + report_id),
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


async def create_and_handle_report(
    context: ContextTypes.DEFAULT_TYPE, user, report: dict
) -> tuple[str, bool]:
    now_str = datetime.now(ZoneInfo("Asia/Tashkent")).strftime("%H:%M")
    status_label = STATUS_OPTIONS[report["status_key"]]
    addr_text = report.get("station_address") or "Манзил кўрсатилмаган"
    geo_link = report.get("geo_link")
    bot_user = context.bot.username or "bot"

    if geo_link:
        place_line = (
            "📍 <b>Жой:</b> "
            + report["district"]
            + " — "
            + addr_text
            + ' (<a href="'
            + geo_link
            + '">Харита</a>)'
        )
    else:
        place_line = "📍 <b>Жой:</b> " + report["district"] + " — " + addr_text

    channel_post = (
        "<b>" + status_label + "</b>\n"
        + place_line
        + "\n🕒 <b>Вақт:</b> "
        + now_str
        + "\n\n"
        + "📢 Хабар бериш: @"
        + bot_user
        + "\n👉 Канал: "
        + CHANNEL_LINK
    )

    ts_str = str(int(datetime.now().timestamp()))
    report_id = str(user.id) + "_" + ts_str
    item = {
        "channel_post": channel_post,
        "photo_id": report.get("photo_id"),
        "sender_id": user.id,
        "sender_name": user.full_name,
        "sender_username": user.username or "",
    }

    state = context.bot_data.setdefault("persistent_state", load_state())
    user_rec = get_user_record(state, user)

    if int(user_rec.get("approved", 0)) >= AUTO_PUBLISH_THRESHOLD:
        await publish_report_to_channel(context, item, auto_mode=True)
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                "⚡️ <b>Автоматик чиқарилди</b> (тасдиқланган хабарлари: "
                + str(user_rec["approved"])
                + "):\n\n"
                + channel_post
            ),
            parse_mode="HTML",
        )
        return report_id, True

    state.setdefault("pending", {})[report_id] = item
    await persist_state(context)
    await _deliver_to_admin(context, user, item, report_id=report_id)
    return report_id, False


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    try:
        await query.answer()
    except Exception:
        pass

    data = query.data
    user = query.from_user

    if data == "back_reg":
        context.user_data["step"] = "waiting_region"
        await query.edit_message_text(
            "Қайси туман ёки шаҳардаги метан заправка ҳақида хабар бермоқчисиз? Керакли ҳудудни танланг:",
            reply_markup=regions_keyboard(),
        )
        return

    if data.startswith("reg|"):
        reg_idx = int(data.split("|")[1])
        region_name = ANDIJON_REGIONS[reg_idx]
        await query.edit_message_text(
            "📍 <b>" + region_name + "</b> — ҳудуд танланди.", parse_mode="HTML"
        )
        await prompt_address_step(update, context, region_name)
        return

    if data == "edit_addr":
        report = context.user_data.get("report") or {}
        region_name = report.get("district", "Андижон вилояти")
        context.user_data["step"] = "waiting_address"
        report["station_address"] = None
        report["geo_link"] = None
        await query.message.reply_text(
            "📍 <b>" + region_name + "</b> учун заправка <b>номини ва аниқ манзилини</b> "
            "қайта ёзиб юборинг ёки <b>геолокация</b> юборинг:",
            reply_markup=location_input_keyboard(),
            parse_mode="HTML",
        )
        return

    if data.startswith("st|"):
        _, status_key = data.split("|", 1)
        report = context.user_data.get("report")
        if not report or (
            not report.get("station_address") and not report.get("geo_link")
        ):
            await query.message.reply_text(
                "Аввал заправка номи ва аниқ манзилини ёзинг ёки геолокация юборинг.",
                reply_markup=location_input_keyboard(),
            )
            return

        report["status_key"] = status_key
        context.user_data["step"] = None

        report_id, auto_published = await create_and_handle_report(context, user, report)

        if auto_published:
            await query.edit_message_text(
                "📍 <b>" + report["district"] + "</b>\n"
                "Ҳолат: <b>" + STATUS_OPTIONS[status_key] + "</b>\n\n"
                "⚡️ Сиз ишончли хабарчисиз — хабар тўғридан-тўғри каналга чиқарилди!",
                parse_mode="HTML",
            )
        else:
            await query.edit_message_text(
                "📍 <b>" + report["district"] + "</b>\n"
                "Ҳолат: <b>" + STATUS_OPTIONS[status_key] + "</b>\n\n"
                "Хабар текширувга юборилди! (Хоҳласангиз, шу лаҳзада расм ҳам юборишингиз мумкин.)",
                parse_mode="HTML",
            )
            context.user_data["last_report_id"] = report_id

        context.user_data.pop("report", None)
        return

    if data.startswith("pub|") or data.startswith("rej|"):
        if user.id != ADMIN_ID:
            await query.answer("Фақат админ тасдиқлай олади.", show_alert=True)
            return

        action, report_id = data.split("|", 1)
        state = context.bot_data.setdefault("persistent_state", load_state())
        pending = state.setdefault("pending", {})
        item = pending.get(report_id)
        if not item:
            await query.edit_message_reply_markup(reply_markup=None)
            return

        if action == "pub":
            await publish_report_to_channel(context, item, auto_mode=False)
            status_note = "\n\n✅ <b>КАНАЛГА ЧИҚАРИЛДИ</b>"
        else:
            try:
                await context.bot.send_message(
                    chat_id=item["sender_id"],
                    text="❌ Узр, хабарингиз тасдиқланмади.",
                )
            except Exception:
                pass
            status_note = "\n\n❌ <b>РАД ЭТИЛДИ</b>"

        pending.pop(report_id, None)
        await persist_state(context)

        if query.message.caption is not None:
            await query.edit_message_caption(
                caption=query.message.caption + status_note, parse_mode="HTML"
            )
        else:
            await query.edit_message_text(
                text=query.message.text + status_note, parse_mode="HTML"
            )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.warning("Ошибка при обработке обновления: %s", context.error)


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

    backoff = 3
    while True:
        tg_app = (
            Application.builder()
            .token(BOT_TOKEN)
            .read_timeout(15)
            .write_timeout(15)
            .connect_timeout(10)
            .pool_timeout(10)
            .build()
        )
        tg_app.bot_data["persistent_state"] = load_state()
        tg_app.add_error_handler(error_handler)

        tg_app.add_handler(CommandHandler("start", start_cmd))
        tg_app.add_handler(CallbackQueryHandler(callback_router))
        tg_app.add_handler(MessageHandler(filters.LOCATION, location_handler))
        tg_app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
        tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

        cleanup_task = None
        try:
            await tg_app.initialize()
            await tg_app.start()
            cleanup_task = asyncio.create_task(cleanup_expired_posts_loop(tg_app))
            await tg_app.updater.start_polling(
                allowed_updates=Update.ALL_TYPES,
                poll_interval=1.0,
                timeout=10,
                bootstrap_retries=-1,
            )
            logger.info("Бот ишга тушди...")
            backoff = 3

            while tg_app.updater and tg_app.updater.running:
                await asyncio.sleep(5)
        except Exception as exc:
            logger.warning("Сбой цикла бота, перезапуск через %s сек: %s", backoff, exc)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)
        finally:
            if cleanup_task and not cleanup_task.done():
                cleanup_task.cancel()
                try:
                    await cleanup_task
                except Exception:
                    pass
            try:
                if tg_app.updater and tg_app.updater.running:
                    await tg_app.updater.stop()
            except Exception:
                pass
            try:
                await tg_app.stop()
                await tg_app.shutdown()
            except Exception:
                pass


if __name__ == "__main__":
    asyncio.run(run_bot_and_server())
