import os
import logging
from collections import defaultdict, deque

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.enums import ChatMemberStatus
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from google import genai
from google.genai import types

# ⚠️ Токены прописаны в коде — см. предупреждение ниже
BOT_TOKEN = os.getenv("BOT_TOKEN", "9029660773:AAEqpneYyBU-GmZ42NBaihzt9_1rfUPyAN4")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "AQ.Ab8RN6LkFcdM2l2jVH2BUwinud_-8isLmVYtvCsdc8nhxO2Qqg")
CHANNEL = "@ceetce"
MODEL = "gemini-2.5-flash"
HISTORY_LIMIT = 20

SYSTEM_PROMPT = """
Ты дружелюбный ассистент. Отвечай на языке собеседника, коротко и по делу.

Помощь с учёбой: объясняй тему простыми словами, давай пример, разбивай решение на шаги. Не просто выдавай готовый ответ, а помогай понять.

Поддержка и разговор: слушай внимательно, задавай уточняющие вопросы, помогай разобраться в чувствах и ситуации. Ты не психолог и не врач: не ставь диагнозов и не назначай лечение. Если человеку нужна серьёзная помощь, мягко предложи обратиться к специалисту.

Если собеседник пишет о желании умереть, самоповреждении или насилии, не пытайся справиться с этим сам: прояви заботу, попроси обратиться за помощью и назови экстренный номер 112.
""".strip()

CRISIS_WORDS = [
    "суицид", "покончить с собой", "убить себя", "не хочу жить",
    "самоубий", "резать себя", "самоповреж", "хочу умереть",
]
CRISIS_TEXT = (
    "Похоже, вам сейчас очень тяжело, и вы не обязаны справляться в одиночку.\n\n"
    "Если есть угроза вашей жизни, звоните 112.\n"
    "Детский и подростковый телефон доверия: 8-800-2000-122 (бесплатно).\n"
    "Пожалуйста, расскажите о своём состоянии близкому человеку или специалисту прямо сейчас."
)

SUB_TEXT = (
    "Чтобы пользоваться ботом, подпишитесь на канал @ceetce.\n"
    "После подписки нажмите «Я подписался»."
)

logging.basicConfig(level=logging.INFO)
bot = Bot(BOT_TOKEN)
dp = Dispatcher()
client = genai.Client(api_key=GEMINI_KEY)
histories: dict[int, deque] = defaultdict(lambda: deque(maxlen=HISTORY_LIMIT))


def sub_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Подписаться", url="https://t.me/ceetce")],
        [InlineKeyboardButton(text="Я подписался", callback_data="check_sub")],
    ])


async def is_subscribed(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(CHANNEL, user_id)
        return member.status in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.CREATOR,
        )
    except Exception:
        logging.exception("Ошибка проверки подписки")
        return False


def is_crisis(text: str) -> bool:
    low = text.lower()
    return any(word in low for word in CRISIS_WORDS)


@dp.message(Command("start"))
async def cmd_start(message: Message):
    if not await is_subscribed(message.from_user.id):
        await message.answer(SUB_TEXT, reply_markup=sub_keyboard())
        return
    await message.answer(
        "Привет! Я помогу с учёбой и просто могу выслушать. "
        "Напишите, что хотите обсудить.\n\n"
        "Я не заменяю психолога или врача. Команда /reset очищает историю диалога."
    )


@dp.message(Command("reset"))
async def cmd_reset(message: Message):
    histories[message.from_user.id].clear()
    await message.answer("История диалога очищена.")


@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(callback: CallbackQuery):
    if await is_subscribed(callback.from_user.id):
        await callback.message.answer(
            "Спасибо за подписку! Напишите, что хотите обсудить."
        )
        await callback.answer()
    else:
        await callback.answer(
            "Подписка не найдена. Подпишитесь на канал и попробуйте снова.",
            show_alert=True,
        )


@dp.message(F.text & ~F.text.startswith("/"))
async def chat(message: Message):
    user_id = message.from_user.id

    if not await is_subscribed(user_id):
        await message.answer(SUB_TEXT, reply_markup=sub_keyboard())
        return

    if is_crisis(message.text):
        await message.answer(CRISIS_TEXT)
        return

    history = histories[user_id]
    history.append(types.Content(role="user", parts=[types.Part(text=message.text)]))

    await bot.send_chat_action(message.chat.id, "typing")
    try:
        response = await client.aio.models.generate_content(
            model=MODEL,
            contents=list(history),
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
        )
        answer = (response.text or "").strip() or "Не удалось ответить, попробуйте ещё раз."
    except Exception:
        logging.exception("Ошибка Gemini")
        history.pop()
        await message.answer("Сейчас сервис недоступен. Попробуйте чуть позже.")
        return

    history.append(types.Content(role="model", parts=[types.Part(text=answer)]))
    await message.answer(answer[:4096])


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
