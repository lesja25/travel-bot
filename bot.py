import asyncio
import hmac
import logging
import re
from html import escape

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyParameters,
)

import config
from analytics import Analytics
import os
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
ADMIN_MESSAGE_TITLE = "НОВОЕ СООБЩЕНИЕ В БОТЕ @traveladvokat_bot!"
# Accept signed notifications sent before the header was simplified.
ADMIN_PREFIXES = (ADMIN_MESSAGE_TITLE + "\n", "📩 " + ADMIN_MESSAGE_TITLE + "\n")

SCREENS = {
    "back_to_main": [
        "Здравствуйте! Рада приветствовать вас!\n\nЯ — Олеся Аблёзгова, кандидат юридических наук, учредитель Правового агентства “РЕАКЦИЯ” и автор экспертного канала “Адвокат туриста”.\n\nЗдесь вы можете:\n\nобратиться за юридической помощью, записаться на консультацию;\n\nприобрести юридические документы и гайды для самостоятельной защиты ваших прав;\n\nобратиться за размещением рекламы в канале “Адвокат туриста”.\n\nВыберите нужный раздел в меню ниже",
        [
            [
                "Запись на консультацию",
                "menu_consultation"
            ],
            [
                "Юридические гайды: задержка, отмена рейса или тура",
                "menu_guides"
            ],
            [
                "Запрос по рекламе",
                "menu_ad_info"
            ],
            [
                "Отзывы",
                "https://t.me/travel_advokat/2423"
            ],
            [
                "Судебная практика",
                "https://reaction64.ru/travel-cases"
            ],
            [
                "Обо мне",
                "menu_about"
            ],
            [
                "О юридической компании",
                "https://reaction64.ru/"
            ]
        ]
    ],
    "menu_consultation": [
        "Юридическая консультация Олеси Аблёзговой\n\nКонсультации проводит кандидат юридических наук, специалист по международному частному и гражданскому праву, а также туристическим делам.\n\nФормат работы и стоимость:\n\n1. Экспресс-консультация\n\n• Возможна в случаях, если у вас срочный или небольшой вопрос, не требующий анализа ваших документов и детального обсуждения.\n• Вы описываете ситуацию и задаете вопрос голосовым или текстовым сообщением (до 10 минут), получаете ответ голосовым сообщением в течение 1-3 часов (в течение рабочего времени).\n• Стоимость: 3 000 ₽\n\n2. Индивидуальная аудиоконсультация (30 мин)\n• Юридический разбор вашей ситуации в режиме телефонного разговора по WhatsApp, Telegram или Яндекс.Телемост (работает без ограничений в РФ) без предварительного изучения документов. \n• Ответы на все сопутствующие вопросы. \n• Стоимость: от 5 000 ₽\n\n3. Индивидуальная юридическая консультация (1-1,5 часа)\n\n• Видео или аудиосозвон (по вашем выбору) по WhatsApp, Telegram или через Яндекс.Телемост (работает без ограничений в РФ).\n\n• Детальный анализ всех ваших документов. \n• Пошаговый разбор вашей ситуации, всесторонняя правовая оценка, стратегия по дальнейшим действиям. \n• Ответы на все сопутствующие вопросы.\n\n• Возможность задать уточняющие вопросы после консультации. \n• Стоимость: от 7 000 ₽\n\n4. Юридическое сопровождение вашего дела\n• Подготовка заявлений, договоров, претензии, жалоб и иных юридически значимых документов;\n• Судебное сопровождение гражданских споров (например, взыскание стоимости билетов, туров, неустоек, штрафов и морального вреда);\n• Стоимость: рассчитывается индивидуально\n\n━━━━━━━━━━━━━━━━━━━━━\nЮридические советы и индивидуальные разборы вашей ситуации в личных сообщениях проводятся только на платной основе (бесплатные советы, памятки и статьи доступны в канале @travel_advokat).\n\nЕсли указанный формат работы вас устраивает, направьте сообщение с краткой информацией:\n\nЧто произошло (даты, авиакомпания или туроператор, суть проблемы);\n\nКакие документы уже есть на руках (билеты, отказ в возврате, чеки расходов).",
        [
            [
                "Написать",
                "contact"
            ],
            [
                "⬅️ Главное меню",
                "back_to_main"
            ]
        ]
    ],
    "menu_guides": [
        "Каталог практических гайдов и инструкций\n\nКаждый гайд — это юридическое руководство с готовыми образцами претензий, разбором судебных прецедентов и алгоритмами действий.\n\nВыберите интересующий гайд, чтобы прочитать краткое описание",
        [
            [
                "Задержка рейса",
                "guide_flight_delay_kover"
            ],
            [
                "Отмена рейса",
                "guide_flight_cancel_kover"
            ],
            [
                "Перенос тура",
                "guide_tour_delay_kover"
            ],
            [
                "Отмена тура",
                "guide_tour_cancel_kover"
            ],
            [
                "⬅️ Главное меню",
                "back_to_main"
            ]
        ]
    ],
    "guide_flight_delay_kover": [
        "<b>Задержка рейса</b>\n\nРейс задержали? Как защитить свои права и вернуть потерянные деньги?\n\nПошаговое юридическое руководство поможет вам самостоятельно собрать доказательства, рассчитать убытки и потребовать их возмещения от авиакомпании.\n\nГайд в формате PDF.\nШаблон претензии к авиакомпании в Word.",
        [
            [
                "Купить гайд",
                "https://web.tribute.tg/p/ODP"
            ],
            [
                "Подробнее о гайде",
                "https://reaction64.ru/plan-kover"
            ],
            [
                "⬅️ Назад к гайдам",
                "menu_guides"
            ],
            [
                "⬅️ Главная",
                "back_to_main"
            ]
        ]
    ],
    "guide_flight_cancel_kover": [
        "<b>Отмена рейса</b>\n\nРейс отменили? Как вернуть стоимость билета и возместить понесённые убытки?\n\nПошаговое юридическое руководство поможет вам разобраться в своих правах, собрать доказательства и самостоятельно предъявить требования авиакомпании.\n\nГайд в формате PDF.\nШаблон претензии к авиакомпании в Word.",
        [
            [
                "Купить гайд",
                "https://web.tribute.tg/p/OE2"
            ],
            [
                "Подробнее о гайде",
                "https://reaction64.ru/plan-kover"
            ],
            [
                "⬅️ Назад к гайдам",
                "menu_guides"
            ],
            [
                "⬅️ Главная",
                "back_to_main"
            ]
        ]
    ],
    "guide_tour_cancel_kover": [
        "<b>Отмена тура</b>\n\nТур отменили? Как вернуть деньги за несостоявшийся отдых и возместить понесённые убытки?\n\nПошаговое юридическое руководство поможет вам разобраться в ответственности туроператора, рассчитать убытки и самостоятельно потребовать возврата денежных средств.\n\nГайд в формате PDF.\nШаблон претензии к туроператору в Word.",
        [
            [
                "Купить гайд",
                "https://web.tribute.tg/p/OE9"
            ],
            [
                "Подробнее о гайде",
                "https://reaction64.ru/plan-kover"
            ],
            [
                "⬅️ Назад к гайдам",
                "menu_guides"
            ],
            [
                "⬅️ Главная",
                "back_to_main"
            ]
        ]
    ],
    "guide_tour_delay_kover": [
        "<b>Перенос тура</b>\n\nТур перенесли? Как вернуть деньги за потерянные дни отдыха и возместить понесённые убытки?\n\nПошаговое юридическое руководство поможет вам рассчитать соразмерное уменьшение стоимости тура, собрать доказательства и самостоятельно предъявить требования туроператору.\n\nГайд в формате PDF.\nШаблон претензии к туроператору в Word.",
        [
            [
                "Купить гайд",
                "https://web.tribute.tg/p/OE3"
            ],
            [
                "Подробнее о гайде",
                "https://reaction64.ru/plan-kover"
            ],
            [
                "⬅️ Назад к гайдам",
                "menu_guides"
            ],
            [
                "⬅️ Главная",
                "back_to_main"
            ]
        ]
    ],
    "menu_about": [
        "Автор блога: Олеся Аблёзгова\n\n• Кандидат юридических наук, соучредитель Правового агентства “РЕАКЦИЯ”;\n• Более 20 лет успешной юридической практики;\n\n• Специализация в области защиты прав туристов, авиапассажиров, а также защите прав с иностранным элементом (иностранные авиакомпании, туроператоры, государственные органы иностранных государств).\n• Эксперт и спикер в СМИ по теме защиты прав туристов;\n• Реальные судебные дела: взыскание сотен тысяч рублей компенсаций при нарушении прав туристов и авиапассажиров, как с российских, так и с иностранных компаний.",
        [
            [
                "Подробнее обо мне на сайте компании",
                "https://reaction64.ru/department"
            ],
            [
                "Интервью и публикации в СМИ",
                "https://reaction64.ru/smi"
            ],
            [
                "Судебная практика",
                "https://reaction64.ru/travel-cases"
            ],
            [
                "⬅️ Главное меню",
                "back_to_main"
            ]
        ]
    ],
    "menu_ad_info": [
        "Размещение рекламы в канале «Адвокат туриста»\n\nДля определения возможности и стоимости размещения рекламного поста, предварительно просим направить информацию о вашей рекламе:\n\n• Примерный текст поста с информацией о рекламируемых товарах, услугах или канале;\n• Примерные даты публикации.\n\nОбратите внимание: без информации о вашем рекламном посте заявки не рассматриваются.\n\nНажмите кнопку ниже, чтобы направить материалы",
        [
            [
                "Направить запрос на рекламу",
                "start_ad_input"
            ],
            [
                "⬅️ Главное меню",
                "back_to_main"
            ]
        ]
    ],
    "start_ad_input": [
        "Отправьте текст вашего рекламного поста\n\nПришлите в ответном сообщении текст поста. Вы также можете прикрепить баннер или изображение к сообщению",
        [
            [
                "Отмена",
                "back_to_main"
            ]
        ]
    ]
}
DELIVERED = "Спасибо! Ваше сообщение направлено.\nМы ответим вам в этом чате в ближайшее рабочее время."
REPLY_TITLE = "Ответ (Адвокат туриста @travel_advokat):"
REPLY_FOOTER = "────────────────────────\n(Вы можете написать ответное сообщение прямо сюда)"

CONTACT_URL = f"https://t.me/{config.LAWYER_USERNAME}"

DESTINATIONS = {f"{screen}_{index}": (CONTACT_URL if target == "contact" else target)
                for screen, (_, buttons) in SCREENS.items()
                for index, (_, target) in enumerate(buttons) if target == "contact" or target.startswith("https://")}
analytics = Analytics(config.BOT_TOKEN, DESTINATIONS)
EXCLUDED_IDS = {config.ADMIN_ID} | {
    int(value) for value in os.getenv("ANALYTICS_EXCLUDE_IDS", "").split(",") if value.strip().isdigit()
}


def track(user_id, kind, detail="", source="direct"):
    if user_id not in EXCLUDED_IDS:
        analytics.record(user_id, kind, detail, source)


def verified_customer(message):
    original = message.reply_to_message
    if not original or not original.from_user or original.from_user.id != bot.id or original.chat.id != config.ADMIN_ID:
        return None
    content = original.text or ""
    if not content.startswith(ADMIN_PREFIXES):
        return None
    match = re.fullmatch(r"#user_([1-9][0-9]{0,15}) ([0-9a-f]{64})", content.rstrip().rsplit("\n", 1)[-1])
    if not match or not hmac.compare_digest(match[2], reply_signature(config.BOT_TOKEN, config.ADMIN_ID, int(match[1]))):
        return None
    return int(match[1])


@dp.message(Command("stats"), F.chat.type == ChatType.PRIVATE, F.from_user.id == config.ADMIN_ID)
async def stats(message: Message):
    period = (message.text or "").split()
    period = period[1] if len(period) == 2 else "day"
    try:
        data = analytics.report(period)
    except ValueError as error:
        await message.answer(str(error))
        return
    counts = {kind: sum(row[2] for row in data["events"] if row[0] == kind)
              for kind in ("start", "button", "section", "price", "contact", "application", "external")}
    exposed, converted = analytics.price_conversion(period)
    paid = data["paying"]
    leads = counts["application"]
    lines = [f"Статистика {period} (UTC)", f"Посетители: {data['users']} (новые {data['new']}, повторные {data['returning']})",
             f"Запуски: {counts['start']}; кнопки: {counts['button']}; разделы: {counts['section']}",
             f"Показ цены: {counts['price']} ({exposed} человек); обращения: {counts['contact']}; заявки: {leads}",
             f"Внешние переходы: {counts['external']}; оплатили: {paid}",
             f"Конверсия после цены: {converted / exposed * 100:.1f}%" if exposed else "Конверсия после цены: —",
             "Выручка: " + (", ".join(f"{amount} {currency}" for currency, amount in sorted(data['revenue'].items())) or "0"),
             "Источники: " + (", ".join(f"{source} {count}" for source, count in data["sources"]) or "—"),
             "Команды: /stats day|week|month|all; /stats_csv [период]; /paid сумма валюта категория (ответом на уведомление клиента)"]
    await message.answer("\n".join(lines))



@dp.message(Command("stats_csv"), F.chat.type == ChatType.PRIVATE, F.from_user.id == config.ADMIN_ID)
async def stats_csv(message: Message):
    parts = (message.text or "").split()
    period = parts[1] if len(parts) == 2 else "month"
    try:
        contents = analytics.csv(period)
    except ValueError as error:
        await message.answer(str(error))
        return
    await message.answer_document(BufferedInputFile(contents, filename=f"analytics-{period}.csv"))


@dp.message(Command("backup"), F.chat.type == ChatType.PRIVATE, F.from_user.id == config.ADMIN_ID)
async def backup_analytics(message: Message):
    from datetime import datetime, timezone
    filename = f"analytics-{datetime.now(timezone.utc):%Y-%m-%d}.sqlite"
    await message.answer_document(BufferedInputFile(analytics.backup(), filename=filename))


@dp.message(Command("paid"), F.chat.type == ChatType.PRIVATE, F.from_user.id == config.ADMIN_ID)
async def paid(message: Message):
    parts = (message.text or "").split()
    user_id = verified_customer(message)
    if len(parts) != 4 or user_id is None or user_id in EXCLUDED_IDS:
        await message.answer("Ответьте на подлинное уведомление о клиенте: /paid 5000 RUB consultation. Категории: consultation, migration, documents, guide, advertising, other")
        return
    try:
        analytics.paid(user_id, parts[1], parts[2].upper(), parts[3].lower(), message.reply_to_message.message_id)
    except ValueError as error:
        await message.answer(str(error))
        return
    await message.answer("Оплата учтена в статистике.")


def keyboard(screen, user_id=None):
    rows = []
    for index, (label, target) in enumerate(SCREENS[screen][1]):
        if target == "contact":
            target = CONTACT_URL
        if user_id not in (None, *EXCLUDED_IDS) and (target.startswith("https://") or target == CONTACT_URL):
            target = analytics.redirect_url(user_id, f"{screen}_{index}")
        action = {"url": target} if target.startswith("https://") else {"callback_data": target}
        rows.append([InlineKeyboardButton(text=label, **action)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start(message: Message):
    await message.answer(SCREENS["back_to_main"][0], reply_markup=keyboard("back_to_main", message.from_user.id))
    track(message.from_user.id, "start", source=(message.text or "").split(maxsplit=1)[1] if len((message.text or "").split(maxsplit=1)) == 2 else "direct")


@dp.callback_query(F.message.chat.type == ChatType.PRIVATE)
async def navigate(callback: CallbackQuery):
    screen = callback.data
    if screen == "pending":
        track(callback.from_user.id, "button", "pending")
        await callback.answer("Материал готовится к размещению.")
        return
    if screen not in SCREENS:
        screen = "back_to_main"
    await callback.answer()
    text = SCREENS[screen][0]
    markup = keyboard(screen, callback.from_user.id)
    track(callback.from_user.id, "button", screen)
    if screen != "back_to_main":
        track(callback.from_user.id, "section", screen)
    if screen == "menu_consultation":
        track(callback.from_user.id, "price", screen)
    if callback.message.text == text and callback.message.reply_markup == markup:
        return
    if callback.message.text:
        await callback.message.edit_text(text, reply_markup=markup)
    else:
        await callback.message.answer(text, reply_markup=markup)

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
        or not original_text.startswith(ADMIN_PREFIXES)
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
        body = message.text or message.caption or ""
        formatted = f"{REPLY_TITLE}\n\n{body}\n{REPLY_FOOTER}"
        size = len(formatted.encode("utf-16-le")) // 2
        if message.text and size <= 4096:
            await bot.send_message(target_user_id, formatted, parse_mode=None)
        elif message.content_type in {"photo", "video", "document", "audio", "animation", "voice"} and size <= 1024:
            await message.copy_to(target_user_id, caption=formatted, parse_mode=None)
        else:
            await bot.send_message(target_user_id, REPLY_TITLE, parse_mode=None)
            await message.copy_to(target_user_id)
            await bot.send_message(target_user_id, REPLY_FOOTER, parse_mode=None)
    except TelegramAPIError as error:
        logger.warning("Ошибка доставки ответа: %s", type(error).__name__)
        await message.answer(
            "Ответ не доставлен. Проверьте, что пользователь может получать сообщения бота, "
            "или повторите отправку в другом формате."
        )
        return

    await message.reply("Ответ доставлен пользователю в чат бота.")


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
        f"<b>От:</b> {user_name} ({user_info})\n"
        f"<b>ID:</b> <code>{user.id}</code>\n\n"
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
        await message.answer("Сообщение не доставлено полностью. Попробуйте отправить его ещё раз.")
        return

    track(user.id, "application", "message")
    await message.answer(DELIVERED, reply_markup=keyboard("back_to_main", user.id))


# ===================== ЗАПУСК БОТА =====================

@dp.errors()
async def log_update_error(event: ErrorEvent) -> bool:
    logger.error("Ошибка обработки обновления: %s", type(event.exception).__name__)
    return True


async def main():
    logger.info("Запуск бота «Помощник Адвоката туриста»...")
    redirect_server = await analytics.serve()
    try:
        await start_polling(bot, dp, "traveladvokat_bot", logger)
    finally:
        if redirect_server:
            await redirect_server.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
