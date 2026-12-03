# Telegram Secret Santa Bot

Organizer creates a game, shares an invite link, people join, the bot draws and privately tells each person who they're giving a present to.

## Setup
1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Install and configure:
   ```sh
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.example .env   # paste your BOT_TOKEN
   ```
3. Run: `.venv/bin/python bot.py`

## Usage (in a private chat with the bot)
- `/newgame Office party` — creates a game (you're auto-joined) and shows the invite link + control panel.
- Share the invite link. Each person who opens it and presses **Start** joins.
- **👥 Participants** — list participants and exclusions.
- **🚫 Add exclusion** — pick two people who must not draw each other (e.g. couples).
- **🎲 Draw** — needs ≥3 people. Everyone gets a private message with their giftee; the game is then locked.
- `/games` — show the panels of all games you organize.

## Tests
`.venv/bin/python -m pytest`
