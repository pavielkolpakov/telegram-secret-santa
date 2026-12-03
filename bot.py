import asyncio
import logging
import os
import secrets

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, Message, User
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

import db
from matching import assign

MIN_PARTICIPANTS = 3
HELP = (
    "🎅 Secret Santa bot\n\n"
    "/newgame <title> — create a game and get an invite link\n"
    "/games — manage the games you organize\n\n"
    "Share the invite link; when everyone has joined, press 🎲 Draw and "
    "each participant gets a private message with their giftee."
)

router = Router()


class Panel(CallbackData, prefix="p"):
    action: str  # list | excl | exA | exB | draw
    game_id: int
    a: int = 0
    b: int = 0


def display(p):
    return f"{p['name']} (@{p['username']})" if p["username"] else p["name"]


def full_name(user: User):
    return user.full_name or str(user.id)


async def invite_link(bot: Bot, game):
    me = await bot.me()
    return f"https://t.me/{me.username}?start=join_{game['code']}"


async def panel_text(bot: Bot, game):
    count = len(await db.participants(game["id"]))
    status = "🔒 drawn" if game["status"] == "drawn" else "🟢 open for joining"
    return (
        f"🎄 {game['title']}\n"
        f"Status: {status}\n"
        f"Participants: {count}\n\n"
        f"Invite link:\n{await invite_link(bot, game)}"
    )


def panel_kb(game_id):
    kb = InlineKeyboardBuilder()
    kb.button(text="👥 Participants", callback_data=Panel(action="list", game_id=game_id))
    kb.button(text="🚫 Add exclusion", callback_data=Panel(action="excl", game_id=game_id))
    kb.button(text="🎲 Draw", callback_data=Panel(action="draw", game_id=game_id))
    kb.adjust(2, 1)
    return kb.as_markup()


async def send_panel(message: Message, bot: Bot, game):
    await message.answer(await panel_text(bot, game), reply_markup=panel_kb(game["id"]))


# ---------- commands ----------

@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject):
    args = command.args or ""
    if not args.startswith("join_"):
        await message.answer(HELP)
        return

    game = await db.get_game_by_code(args.removeprefix("join_"))
    if game is None:
        await message.answer("❌ This invite link is not valid.")
        return
    if game["status"] != "open":
        await message.answer(f"❌ The draw for “{game['title']}” has already happened.")
        return

    user = message.from_user
    added = await db.add_participant(game["id"], user.id, full_name(user), user.username)
    if added:
        await message.answer(
            f"✅ You joined “{game['title']}”! You'll get a message here once the draw happens."
        )
    else:
        await message.answer(f"You're already in “{game['title']}”.")


@router.message(Command("newgame"), F.chat.type == "private")
async def cmd_newgame(message: Message, command: CommandObject, bot: Bot):
    title = (command.args or "Secret Santa").strip()[:100]
    user = message.from_user
    game_id = await db.create_game(secrets.token_urlsafe(8), title, user.id)
    await db.add_participant(game_id, user.id, full_name(user), user.username)
    await send_panel(message, bot, await db.get_game(game_id))


@router.message(Command("games"), F.chat.type == "private")
async def cmd_games(message: Message, bot: Bot):
    games = await db.games_by_organizer(message.from_user.id)
    if not games:
        await message.answer("You don't organize any games yet. Use /newgame <title>.")
        return
    for game in games:
        await send_panel(message, bot, game)


@router.message(Command("newgame", "games"))
async def cmd_private_only(message: Message):
    await message.answer("Please message me privately to manage games.")


# ---------- organizer panel ----------

async def own_game(cb: CallbackQuery, game_id, need_open=False):
    """Return the game if the caller organizes it (and it's open if required), else answer with an alert."""
    game = await db.get_game(game_id)
    if game is None or game["organizer_id"] != cb.from_user.id:
        await cb.answer("Only the organizer can do this.", show_alert=True)
        return None
    if need_open and game["status"] != "open":
        await cb.answer("The draw has already happened.", show_alert=True)
        return None
    return game


@router.callback_query(Panel.filter(F.action == "list"))
async def on_list(cb: CallbackQuery, callback_data: Panel):
    game = await own_game(cb, callback_data.game_id)
    if not game:
        return
    people = await db.participants(game["id"])
    names = {p["user_id"]: p["name"] for p in people}
    lines = [f"👥 {game['title']} — {len(people)} participant(s):"]
    lines += [f"{i}. {display(p)}" for i, p in enumerate(people, 1)]
    excl = await db.exclusions(game["id"])
    if excl:
        lines.append("\n🚫 Exclusions:")
        lines += [f"• {names.get(a, a)} ↔ {names.get(b, b)}" for a, b in excl]
    await cb.message.answer("\n".join(lines))
    await cb.answer()


def people_kb(game_id, people, action, a=0):
    kb = InlineKeyboardBuilder()
    for p in people:
        if p["user_id"] == a:
            continue
        if action == "exA":
            data = Panel(action="exA", game_id=game_id, a=p["user_id"])
        else:
            data = Panel(action="exB", game_id=game_id, a=a, b=p["user_id"])
        kb.button(text=display(p), callback_data=data)
    kb.adjust(1)
    return kb.as_markup()


@router.callback_query(Panel.filter(F.action == "excl"))
async def on_excl(cb: CallbackQuery, callback_data: Panel):
    game = await own_game(cb, callback_data.game_id, need_open=True)
    if not game:
        return
    people = await db.participants(game["id"])
    if len(people) < 2:
        await cb.answer("Need at least 2 participants.", show_alert=True)
        return
    await cb.message.answer(
        "🚫 Who should NOT be matched? Pick the first person:",
        reply_markup=people_kb(game["id"], people, "exA"),
    )
    await cb.answer()


@router.callback_query(Panel.filter(F.action == "exA"))
async def on_excl_a(cb: CallbackQuery, callback_data: Panel):
    game = await own_game(cb, callback_data.game_id, need_open=True)
    if not game:
        return
    people = await db.participants(game["id"])
    first = next((p for p in people if p["user_id"] == callback_data.a), None)
    if first is None:
        await cb.answer("That person is no longer in the game.", show_alert=True)
        return
    await cb.message.edit_text(
        f"🚫 {first['name']} should not be matched with:",
        reply_markup=people_kb(game["id"], people, "exB", a=callback_data.a),
    )
    await cb.answer()


@router.callback_query(Panel.filter(F.action == "exB"))
async def on_excl_b(cb: CallbackQuery, callback_data: Panel):
    game = await own_game(cb, callback_data.game_id, need_open=True)
    if not game:
        return
    names = {p["user_id"]: p["name"] for p in await db.participants(game["id"])}
    a, b = callback_data.a, callback_data.b
    if a not in names or b not in names:
        await cb.answer("That person is no longer in the game.", show_alert=True)
        return
    await db.add_exclusion(game["id"], a, b)
    await cb.message.edit_text(f"✅ {names[a]} and {names[b]} won't draw each other.")
    await cb.answer()


@router.callback_query(Panel.filter(F.action == "draw"))
async def on_draw(cb: CallbackQuery, callback_data: Panel, bot: Bot):
    game = await own_game(cb, callback_data.game_id, need_open=True)
    if not game:
        return
    people = await db.participants(game["id"])
    if len(people) < MIN_PARTICIPANTS:
        await cb.answer(f"Need at least {MIN_PARTICIPANTS} participants.", show_alert=True)
        return

    excl = {frozenset(pair) for pair in await db.exclusions(game["id"])}
    mapping = assign([p["user_id"] for p in people], excl)
    if mapping is None:
        await cb.answer(
            "No valid draw exists with the current exclusions.", show_alert=True
        )
        return
    if not await db.save_draw(game["id"], mapping):
        await cb.answer("The draw has already happened.", show_alert=True)
        return
    await cb.answer("🎲 Drawn!")

    by_id = {p["user_id"]: p for p in people}
    failed = []
    for giver, receiver in mapping.items():
        try:
            await bot.send_message(
                giver,
                f"🎅 Secret Santa “{game['title']}”\n\n"
                f"You are preparing a present for: 🎁 {display(by_id[receiver])}\n\n"
                "Keep it secret!",
            )
        except TelegramAPIError:
            failed.append(by_id[giver]["name"])

    text = f"🎲 The draw for “{game['title']}” is done! Everyone got a private message."
    if failed:
        text += (
            "\n\n⚠️ Couldn't message: " + ", ".join(failed)
            + " (they may have blocked the bot)."
        )
    await cb.message.answer(text)


async def main():
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    await db.connect(os.getenv("DB_PATH", "santa.db"))
    bot = Bot(os.environ["BOT_TOKEN"])
    dp = Dispatcher()
    dp.include_router(router)
    try:
        await dp.start_polling(bot)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
