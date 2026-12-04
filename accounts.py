import hashlib
import hmac
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse

from database import connect

router = APIRouter()
HERE = Path(__file__).resolve().parent
COOKIE_NAME = "typing_session"
ONE_WEEK = 7 * 24 * 60 * 60
NO_CACHE = {"Cache-Control": "no-cache"}


def make_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_password(password: str, salt: str) -> str:
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        600000,
    )
    return hashed.hex()


def get_current_user(request: Request):
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None

    token_hash = make_hash(token)

    with connect() as db:
        row = db.execute(
            """
            SELECT players.id, players.username
            FROM sessions
            JOIN players ON players.id = sessions.player_id
            WHERE sessions.token_hash = %s
              AND sessions.expires_at > CURRENT_TIMESTAMP
            """,
            (token_hash,),
        ).fetchone()

    if not row:
        return None

    name = row["username"]
    if not name:
        name = "Player " + str(row["id"])

    return {"id": row["id"], "username": name}


# --- Pages ---

@router.get("/", include_in_schema=False)
def home_page(request: Request):
    if get_current_user(request):
        return RedirectResponse("/game")
    return FileResponse(HERE / "trycatch.html", headers=NO_CACHE)


@router.get("/game", include_in_schema=False)
def game_page(request: Request):
    if not get_current_user(request):
        return RedirectResponse("/")
    return FileResponse(HERE / "typinggame.html", headers=NO_CACHE)


@router.get("/assets/{filename}", include_in_schema=False)
def assets(filename: str):
    allowed = ["typinggame.css", "typinggame.js", "keyline-logo.png"]
    if filename not in allowed:
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(HERE / filename, headers=NO_CACHE)


# --- Sign Up, Login, Logout ---

@router.post("/signup", status_code=201)
def signup(data: dict):
    email = data.get("email", "")
    password = data.get("password", "")

    if type(email) is not str or type(password) is not str:
        raise HTTPException(status_code=422, detail="Enter your email and password.")

    email = email.strip().lower()
    if "@" not in email or "." not in email:
        raise HTTPException(status_code=422, detail="Enter a valid email.")
    if len(password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters.")

    salt = secrets.token_hex(16)
    pw_hash = hash_password(password, salt)

    with connect() as db:
        created = db.execute(
            """
            INSERT INTO players (email, salt, password_hash)
            VALUES (%s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            RETURNING id
            """,
            (email, salt, pw_hash),
        ).fetchone()

    if not created:
        raise HTTPException(status_code=409, detail="Email already registered.")

    return {"message": "Account created!"}


@router.post("/login")
def login(data: dict, response: Response):
    login_name = data.get("email") or data.get("username") or ""
    password = data.get("password") or ""

    if type(login_name) is not str or type(password) is not str:
        raise HTTPException(status_code=422, detail="Enter your email and password.")

    login_name = login_name.strip().lower()
    if not login_name or len(password) < 8:
        raise HTTPException(status_code=401, detail="Wrong email or password.")

    with connect() as db:
        player = db.execute(
            """
            SELECT id, username, salt, password_hash
            FROM players
            WHERE email = %s OR username = %s
            """,
            (login_name, login_name),
        ).fetchone()

        if not player:
            raise HTTPException(status_code=401, detail="Wrong email or password.")

        entered_hash = hash_password(password, player["salt"])
        if not hmac.compare_digest(entered_hash, player["password_hash"]):
            raise HTTPException(status_code=401, detail="Wrong email or password.")

        token = secrets.token_urlsafe(32)
        token_hash = make_hash(token)

        db.execute(
            "INSERT INTO sessions (token_hash, player_id) VALUES (%s, %s)",
            (token_hash, player["id"]),
        )

    name = player["username"]
    if not name:
        name = "Player " + str(player["id"])

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=ONE_WEEK,
        httponly=True,
        samesite="lax",
    )
    return {"username": name}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        token_hash = make_hash(token)
        with connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))

    response.delete_cookie(COOKIE_NAME)
    return {"message": "Signed out."}