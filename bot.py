import asyncio
import hmac
import logging
import re
from html import escape
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.types import (
    CallbackQuery,
    ErrorEvent,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyParameters,
)

import config
from bot_security import IntakeLimit, reply_signature, start_polling

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logging.getLogger("aiogram.event").setLevel(logging.CRITICAL)

# Инициализация бота с поддержкой aiogram 3.7+
bot = Bot(
    token=config.BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher()
intake_limit = IntakeLimit()
ADMIN_MESSAGE_TITLE = "📩 НОВОЕ СООБЩЕНИЕ В БОТЕ @traveladvokat_bot!"

BASE_DIR = Path(__file__).parent


# ===================== КЛАВИАТУРЫ =====================

def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Главное меню бота (6 кнопок)"""
    keyboard = [
        [InlineKeyboardButton(text="🗓 Запись на консультацию", callback_data="menu_consultation")],
        [InlineKeyboardButton(text="🎁 Бесплатные материалы", callback_data="menu_free_materials")],
        [InlineKeyboardButton(text="📖 Полезные гайды", callback_data="menu_guides")],
        [
            InlineKeyboardButton(text="⭐ Отзывы", url=config.REVIEWS_URL),
            InlineKeyboardButton(text="👩‍💼 Обо мне", callback_data="menu_about"),
        ],
        [InlineKeyboardButton(text="🏛 О юридической компании", url=config.COMPANY_SITE_URL)],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_consultation_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура экрана консультаций с фильтром"""
    keyboard = [
        [InlineKeyboardButton(text="✍️ Написать здесь", callback_data="write_to_admin")],
        [InlineKeyboardButton(text="💬 Написать юристу (перейти в диалог)", url=f"https://t.me/{config.LAWYER_USERNAME}")],
        [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="back_to_main")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_free_materials_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура бесплатных материалов из канала"""
    links = config.FREE_MATERIALS_LINKS
    keyboard = [
        [InlineKeyboardButton(text="📋 Памятка «Авиаколлапс»", url=links["avia_collapse"])],
        [InlineKeyboardButton(text="✈️ Памятка пассажирам при задержке", url=links["passengers_memo"])],
        [InlineKeyboardButton(text="📕 Паспортная энциклопедия", url=links["passport_encyclopedia"])],
        [InlineKeyboardButton(text="🛃 Таможенная энциклопедия", url=links["customs_encyclopedia"])],
        [InlineKeyboardButton(text="🇹🇭 Тайская энциклопедия", url=links["thai_encyclopedia"])],
        [InlineKeyboardButton(text="⚖️ Взыскание убытков с АК и ТО", url=links["claim_damages"])],
        [InlineKeyboardButton(text="🏝 Что делать при отмене тура", url=links["tour_cancellation"])],
        [InlineKeyboardButton(text="🚨 Действия туристов при ЧС в мире", url=links["emergency_situations"])],
        [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="back_to_main")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_guides_catalog_keyboard() -> InlineKeyboardMarkup:
    """Каталог полезных гайдов (6 подразделов)"""
    keyboard = [
        [InlineKeyboardButton(text="✈️ Задержка рейса (план «Ковёр»)", callback_data="guide_flight_delay_kover")],
        [InlineKeyboardButton(text="🚫 Отмена рейса (план «Ковёр»)", callback_data="guide_flight_cancel_kover")],
        [InlineKeyboardButton(text="🏝 Отмена тура (план «Ковёр»)", callback_data="guide_tour_cancel_kover")],
        [InlineKeyboardButton(text="⏳ Задержка тура (план «Ковёр»)", callback_data="guide_tour_delay_kover")],
        [InlineKeyboardButton(text="🇹🇭 Гайд по Таиланду", callback_data="guide_thailand_guide")],
        [InlineKeyboardButton(text="📍 Гайд по локациям", callback_data="guide_locations_guide")],
        [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="back_to_main")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_single_guide_keyboard(guide_key: str) -> InlineKeyboardMarkup:
    """Две кнопки для конкретного гайда: Купить и Подробная информация"""
    guide = config.GUIDES_DATA[guide_key]
    keyboard = [
        [InlineKeyboardButton(text="ℹ️ Подробная информация о гайде", url=guide["info_url"])],
        [InlineKeyboardButton(text="⬅️ Назад к гайдам", callback_data="menu_guides")],
    ]
    if guide["buy_url"]:
        keyboard.insert(0, [InlineKeyboardButton(text="💳 Купить гайд", url=guide["buy_url"])])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_about_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для раздела Обо мне"""
    keyboard = [
        [InlineKeyboardButton(text="📢 Канал «Адвокат туриста»", url=config.CHANNEL_URL)],
        [InlineKeyboardButton(text="🏛 Сайт Правового агентства [RE]Акция", url=config.COMPANY_SITE_URL)],
        [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="back_to_main")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# ===================== ТЕКСТЫ И ОБРАБОТЧИКИ =====================

WELCOME_TEXT = (
    "<b>Здравствуйте! Рада приветствовать вас!</b> 💼\n\n"
    "Я — <b>Олеся Аблёзгова</b>, кандидат юридических наук, соучредитель Правового агентства <b>«[RE]Акция»</b> "
    "и автор экспертного канала <b>«Адвокат туриста»</b>.\n\n"
    "Этот бот — ваш надежный юридический помощник в путешествиях:\n"
    "• <b>Запись на индивидуальную консультацию</b> с разбором документов;\n"
    "• <b>Полезные гайды и инструкции</b> по возврату денег и убытков;\n"
    "• <b>Бесплатные материалы и энциклопедии</b> на случай форс-мажоров в дороге.\n\n"
    "Выберите нужный раздел в меню ниже 👇"
)


@dp.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start(message: Message):
    """Стартовое сообщение бота (с фото при наличии welcome.jpg)"""
    photo_path = BASE_DIR / "welcome.jpg"

    if photo_path.exists():
        photo = FSInputFile(photo_path)
        await message.answer_photo(
            photo=photo,
            caption=WELCOME_TEXT,
            reply_markup=get_main_menu_keyboard(),
        )
    else:
        await message.answer(
            text=WELCOME_TEXT,
            reply_markup=get_main_menu_keyboard(),
        )


@dp.callback_query(F.message.chat.type == ChatType.PRIVATE, F.data == "back_to_main")
async def callback_back_to_main(callback: CallbackQuery):
    """Возврат в главное меню"""
    try:
        await callback.message.edit_text(
            text=WELCOME_TEXT,
            reply_markup=get_main_menu_keyboard(),
        )
    except TelegramBadRequest:
        await callback.message.answer(
            text=WELCOME_TEXT,
            reply_markup=get_main_menu_keyboard(),
        )
    await callback.answer()


# ===================== РАЗДЕЛ: ЗАПИСЬ НА КОНСУЛЬТАЦИЮ =====================

@dp.callback_query(F.message.chat.type == ChatType.PRIVATE, F.data == "menu_consultation")
async def show_consultation(callback: CallbackQuery):
    text = (
        "<b>⚖️ Юридическая консультация Олеси Аблёзговой</b>\n\n"
        "Консультации проводит кандидат юридических наук, специалист по туристскому праву "
        "и спорам с авиаперевозчиками.\n\n"
        "<b>Форматы работы и стоимость:</b>\n\n"
        "1️⃣ <b>Письменный экспресс-разбор ситуации</b>\n"
        "• Анализ ваших авиабилетов, договоров с туроператором и переписки;\n"
        "• Правовой вывод: положена ли компенсация, каковы шансы в суде и сколько можно взыскать;\n"
        "• <i>Стоимость: от 3 000 ₽</i>\n\n"
        "2️⃣ <b>Индивидуальная онлайн-консультация (45–60 мин)</b>\n"
        "• Видео- или аудиосозвон с детальным аудитом всех документов;\n"
        "• Пошаговая персональная стратегия переговоров с компанией или обращения в суд;\n"
        "• Ответы на все сопутствующие вопросы;\n"
        "• <i>Стоимость: от 7 000 ₽</i>\n\n"
        "3️⃣ <b>Сопровождение «под ключ» / Досудебная претензия и иск</b>\n"
        "• Подготовка юридически безупречной претензии, жалоб в Роспотребнадзор и Росавиацию;\n"
        "• Судебное взыскание стоимости билетов, неустоек, штрафов и морального вреда;\n"
        "• <i>Стоимость: рассчитывается индивидуально</i>\n\n"
        "━━━━━━━━━━━━━━━━━━━━━\n"
        "⚠️ <b>ПРАВИЛА ОБРАЩЕНИЯ:</b>\n"
        "<i>Я ценю профессиональное время, поэтому индивидуальные разборы в личных сообщениях "
        "проводятся только на платной основе (все базовые памятки и статьи доступны бесплатно "
        "в канале @travel_advokat).</i>\n\n"
        "<b>Если указанная стоимость и формат вас устраивают:</b>\n"
        "Напишите здесь или в личном чате. Кратко опишите ситуацию:\n"
        "1. Что произошло (даты, авиакомпания или туроператор, суть проблемы);\n"
        "2. Какие документы уже есть на руках (билеты, отказ в возврате, чеки расходов).\n\n"
        "Жду ваше сообщение! 👇"
    )
    await callback.message.edit_text(text=text, reply_markup=get_consultation_keyboard())
    await callback.answer()


# ===================== РАЗДЕЛ: БЕСПЛАТНЫЕ МАТЕРИАЛЫ =====================

@dp.callback_query(F.message.chat.type == ChatType.PRIVATE, F.data == "menu_free_materials")
async def show_free_materials(callback: CallbackQuery):
    text = (
        "<b>🎁 База знаний и бесплатные материалы</b>\n\n"
        "Здесь собраны ключевые памятки, чек-листы и энциклопедии из закрепленных "
        "сообщений канала <b>«Адвокат туриста»</b> (@travel_advokat).\n\n"
        "Нажмите на интересующую тему, чтобы открыть подробную статью:"
    )
    await callback.message.edit_text(text=text, reply_markup=get_free_materials_keyboard())
    await callback.answer()


# ===================== РАЗДЕЛ: ПОЛЕЗНЫЕ ГАЙДЫ =====================

@dp.callback_query(F.message.chat.type == ChatType.PRIVATE, F.data == "menu_guides")
async def show_guides_catalog(callback: CallbackQuery):
    text = (
        "<b>📖 Каталог практических гайдов и инструкций</b>\n\n"
        "Каждый гайд — это выверенное юридическое руководство с готовыми образцами "
        "претензий, разбором судебных прецедентов и алгоритмами действий при форс-мажорах.\n\n"
        "Выберите интересующий гайд, чтобы прочитать краткое описание 👇"
    )
    await callback.message.edit_text(text=text, reply_markup=get_guides_catalog_keyboard())
    await callback.answer()


@dp.callback_query(F.message.chat.type == ChatType.PRIVATE, F.data.startswith("guide_"))
async def show_single_guide(callback: CallbackQuery):
    guide_key = callback.data.replace("guide_", "")
    guide = config.GUIDES_DATA.get(guide_key)

    if not guide:
        await callback.answer("Гайд не найден", show_alert=True)
        return

    await callback.message.edit_text(
        text=guide["description"],
        reply_markup=get_single_guide_keyboard(guide_key),
    )
    await callback.answer()


# ===================== РАЗДЕЛ: ОБО МНЕ =====================

@dp.callback_query(F.message.chat.type == ChatType.PRIVATE, F.data == "menu_about")
async def show_about(callback: CallbackQuery):
    text = (
        "<b>👩‍💼 Об авторе: Олеся Аблёзгова</b>\n\n"
        "• <b>Кандидат юридических наук</b>, соучредитель Правового агентства <b>«[RE]Акция»</b>;\n"
        "• Автор экспертного телеграм-канала <b>«Адвокат туриста»</b> (@travel_advokat);\n"
        "• Более 10 лет успешной практики в защите прав потребителей, туристов и авиапассажиров;\n"
        "• Регулярный спикер правовых СМИ и эксперт по спорам с авиакомпаниями и туроператорами;\n"
        "• Реальные судебные победы: взыскание сотен тысяч рублей компенсаций при отказах перевозчиков.\n\n"
        "Подписывайтесь на канал и изучайте судебную практику в закреплённых сообщениях!"
    )
    await callback.message.edit_text(text=text, reply_markup=get_about_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "write_to_admin", F.message.chat.type == ChatType.PRIVATE)
async def write_to_admin(callback: CallbackQuery):
    await callback.message.edit_text(
        "💬 Кратко опишите вашу ситуацию прямо в этом чате. "
        "При необходимости прикрепите фото, документ или голосовое сообщение.",
        reply_markup=get_consultation_keyboard(),
    )
    await callback.answer()


# ===================== ПЕРЕПИСКА С АДМИНИСТРАТОРОМ =====================

@dp.message(F.chat.type == ChatType.PRIVATE, F.from_user.id == config.ADMIN_ID, F.reply_to_message)
async def process_admin_reply(message: Message):
    original = message.reply_to_message
    original_text = original.text or ""
    match = re.fullmatch(
        r"#user_([1-9][0-9]{0,15}) ([0-9a-f]{64})",
        original_text.rstrip().rsplit("\n", 1)[-1],
    )
    if (
        not original.from_user
        or original.from_user.id != bot.id
        or not original_text.startswith(ADMIN_MESSAGE_TITLE + "\n")
        or original.chat.id != config.ADMIN_ID
        or not match
        or not hmac.compare_digest(
            match[2], reply_signature(config.BOT_TOKEN, config.ADMIN_ID, int(match[1]))
        )
    ):
        await message.answer("Чтобы ответить пользователю, нажмите «Ответить» на уведомлении «НОВОЕ СООБЩЕНИЕ».")
        return

    target_user_id = int(match.group(1))
    try:
        await message.copy_to(chat_id=target_user_id)
    except TelegramAPIError as error:
        logger.warning("Ошибка доставки ответа: %s", type(error).__name__)
        await message.answer(
            "❌ Ответ не доставлен. Проверьте, что пользователь может получать сообщения бота, "
            "или повторите отправку в другом формате."
        )
        return

    await message.reply("✅ Ответ доставлен пользователю в чат бота.")


@dp.message(F.chat.type == ChatType.PRIVATE, F.from_user)
async def handle_any_user_message(message: Message):
    """Доставляет входящие сообщения администратору и подтверждает успешную отправку."""
    user = message.from_user
    if user.id == config.ADMIN_ID:
        await message.answer("Для ответа пользователю ответьте на уведомление о его обращении.")
        return
    if not intake_limit.allow(user.id):
        return
    user_name = escape(user.full_name)
    user_info = f"@{escape(user.username)}" if user.username else "без username"
    admin_header = (
        f"<b>{ADMIN_MESSAGE_TITLE}</b>\n\n"
        f"👤 <b>От:</b> {user_name} ({user_info})\n"
        f"🆔 <b>ID:</b> <code>{user.id}</code>\n\n"
        "Чтобы ответить пользователю, нажмите «Ответить» на этом уведомлении.\n"
        f"#user_{user.id} {reply_signature(config.BOT_TOKEN, config.ADMIN_ID, user.id)}"
    )
    try:
        copied = await message.copy_to(chat_id=config.ADMIN_ID)
        await bot.send_message(
            chat_id=config.ADMIN_ID,
            text=admin_header,
            reply_parameters=ReplyParameters(message_id=copied.message_id),
        )
    except TelegramAPIError as error:
        logger.warning("Ошибка доставки обращения: %s", type(error).__name__)
        await message.answer("❌ Сообщение не доставлено полностью. Попробуйте отправить его ещё раз.")
        return

    await message.answer(
        "✅ <b>Спасибо! Ваше сообщение передано Олесе.</b>\n\n"
        "Она ответит вам прямо в этом чате в ближайшее рабочее время.",
        reply_markup=get_main_menu_keyboard(),
    )


# ===================== ЗАПУСК БОТА =====================

@dp.errors()
async def log_update_error(event: ErrorEvent) -> bool:
    logger.error("Ошибка обработки обновления: %s", type(event.exception).__name__)
    return True


async def main():
    logger.info("Запуск бота «Помощник Адвоката туриста»...")
    await start_polling(bot, dp, "traveladvokat_bot", logger)


if __name__ == "__main__":
    asyncio.run(main())
