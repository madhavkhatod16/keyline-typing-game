CREATE TABLE IF NOT EXISTS players (
    id SERIAL PRIMARY KEY,
    email TEXT UNIQUE,
    salt TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    username TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (CURRENT_TIMESTAMP + INTERVAL '7 days')
);

CREATE TABLE IF NOT EXISTS typing_games (
    id SERIAL PRIMARY KEY,
    player_id INTEGER REFERENCES players(id),
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    correct INTEGER CHECK (correct >= 0),
    wrong INTEGER CHECK (wrong >= 0)
);