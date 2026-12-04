from fastapi import FastAPI, HTTPException, Request
import uvicorn

import accounts
from database import connect

app = FastAPI(title="Typing Game API")
app.include_router(accounts.router)

ROUND_SECONDS = 180
MAX_INT = 2147483647


def get_player(request: Request):
    player = accounts.get_current_user(request)
    if not player:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return player


def check_number(value, min_value=0):
    if type(value) is not int or value < min_value or value > MAX_INT:
        raise HTTPException(status_code=422, detail="Invalid number.")


def score_response(game_id: int, correct: int, wrong: int):
    words = correct / 5.0
    minutes = ROUND_SECONDS / 60.0
    wpm = round(words / minutes)
    return {
        "id": game_id,
        "correct": correct,
        "wrong": wrong,
        "seconds": ROUND_SECONDS,
        "wpm": wpm,
    }


@app.post("/games", status_code=201)
def start_game(request: Request):
    player = get_player(request)
    with connect() as db:
        row = db.execute(
            "INSERT INTO typing_games (player_id) VALUES (%s) RETURNING id",
            (player["id"],),
        ).fetchone()
    return {"id": row["id"], "seconds": ROUND_SECONDS}


@app.post("/games/{game_id}/score")
def save_score(game_id: int, counts: dict, request: Request):
    check_number(game_id, min_value=1)
    correct = counts.get("correct")
    wrong = counts.get("wrong")
    check_number(correct, min_value=0)
    check_number(wrong, min_value=0)

    player = get_player(request)
    with connect() as db:
        game = db.execute(
            """
            SELECT id, correct, wrong, CURRENT_TIMESTAMP - started_at AS time_played
            FROM typing_games
            WHERE id = %s AND player_id = %s
            FOR UPDATE
            """,
            (game_id, player["id"]),
        ).fetchone()

        if not game:
            raise HTTPException(status_code=404, detail="Game not found.")
        if game["correct"] is not None:
            return score_response(game["id"], game["correct"], game["wrong"])
        if game["time_played"].total_seconds() < ROUND_SECONDS:
            raise HTTPException(status_code=409, detail="The score is not ready yet.")

        db.execute(
            "UPDATE typing_games SET correct = %s, wrong = %s WHERE id = %s",
            (correct, wrong, game_id),
        )

    return score_response(game_id, correct, wrong)


@app.get("/games/{game_id}/score")
def get_score(game_id: int, request: Request):
    check_number(game_id, min_value=1)
    player = get_player(request)

    with connect() as db:
        game = db.execute(
            "SELECT id, correct, wrong FROM typing_games WHERE id = %s AND player_id = %s",
            (game_id, player["id"]),
        ).fetchone()

    if not game:
        raise HTTPException(status_code=404, detail="Game not found.")
    if game["correct"] is None:
        raise HTTPException(status_code=409, detail="The score is not ready yet.")

    return score_response(game["id"], game["correct"], game["wrong"])


@app.get("/leaderboard")
def leaderboard(request: Request):
    player = get_player(request)

    with connect() as db:
        rows = db.execute(
            """
            SELECT typing_games.id,
                   typing_games.correct,
                   typing_games.wrong,
                   players.id AS player_id,
                   players.username
            FROM typing_games
            LEFT JOIN players ON players.id = typing_games.player_id
            WHERE typing_games.correct IS NOT NULL
            ORDER BY typing_games.correct DESC, typing_games.wrong ASC, typing_games.id ASC
            LIMIT 10
            """
        ).fetchall()

    scores = []
    for row in rows:
        name = row["username"]
        if not name:
            if row["player_id"]:
                name = "Player " + str(row["player_id"])
            else:
                name = "Guest"

        item = score_response(row["id"], row["correct"], row["wrong"])
        item["username"] = name
        scores.append(item)

    return {"username": player["username"], "scores": scores}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)