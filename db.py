import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    organizer_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS participants (
    game_id INTEGER NOT NULL REFERENCES games(id),
    user_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    username TEXT,
    PRIMARY KEY (game_id, user_id)
);
CREATE TABLE IF NOT EXISTS exclusions (
    game_id INTEGER NOT NULL REFERENCES games(id),
    user_a INTEGER NOT NULL,
    user_b INTEGER NOT NULL,
    PRIMARY KEY (game_id, user_a, user_b)
);
CREATE TABLE IF NOT EXISTS assignments (
    game_id INTEGER NOT NULL REFERENCES games(id),
    giver_id INTEGER NOT NULL,
    receiver_id INTEGER NOT NULL,
    PRIMARY KEY (game_id, giver_id)
);
"""

_conn: aiosqlite.Connection | None = None


async def connect(path):
    global _conn
    _conn = await aiosqlite.connect(path)
    _conn.row_factory = aiosqlite.Row
    await _conn.executescript(SCHEMA)
    await _conn.commit()


async def close():
    if _conn:
        await _conn.close()


async def create_game(code, title, organizer_id):
    cur = await _conn.execute(
        "INSERT INTO games (code, title, organizer_id) VALUES (?, ?, ?)",
        (code, title, organizer_id),
    )
    await _conn.commit()
    return cur.lastrowid


async def get_game(game_id):
    cur = await _conn.execute("SELECT * FROM games WHERE id = ?", (game_id,))
    return await cur.fetchone()


async def get_game_by_code(code):
    cur = await _conn.execute("SELECT * FROM games WHERE code = ?", (code,))
    return await cur.fetchone()


async def games_by_organizer(organizer_id):
    cur = await _conn.execute(
        "SELECT * FROM games WHERE organizer_id = ? ORDER BY id", (organizer_id,)
    )
    return await cur.fetchall()


async def add_participant(game_id, user_id, name, username):
    """Returns True if added, False if already a participant."""
    cur = await _conn.execute(
        "INSERT OR IGNORE INTO participants (game_id, user_id, name, username) VALUES (?, ?, ?, ?)",
        (game_id, user_id, name, username),
    )
    await _conn.commit()
    return cur.rowcount == 1


async def participants(game_id):
    cur = await _conn.execute(
        "SELECT * FROM participants WHERE game_id = ? ORDER BY rowid", (game_id,)
    )
    return await cur.fetchall()


async def add_exclusion(game_id, a, b):
    a, b = sorted((a, b))
    await _conn.execute(
        "INSERT OR IGNORE INTO exclusions (game_id, user_a, user_b) VALUES (?, ?, ?)",
        (game_id, a, b),
    )
    await _conn.commit()


async def exclusions(game_id):
    cur = await _conn.execute(
        "SELECT user_a, user_b FROM exclusions WHERE game_id = ?", (game_id,)
    )
    return [(r["user_a"], r["user_b"]) for r in await cur.fetchall()]


async def save_draw(game_id, mapping):
    """Store assignments and lock the game. Returns False if it was already drawn."""
    cur = await _conn.execute(
        "UPDATE games SET status = 'drawn' WHERE id = ? AND status = 'open'", (game_id,)
    )
    if cur.rowcount != 1:
        await _conn.rollback()
        return False
    await _conn.executemany(
        "INSERT INTO assignments (game_id, giver_id, receiver_id) VALUES (?, ?, ?)",
        [(game_id, g, r) for g, r in mapping.items()],
    )
    await _conn.commit()
    return True
