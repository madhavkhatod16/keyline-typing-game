# Keyline Typing Game

Create an account with your email and password, then sign in. The first character you type on the game page starts a three-minute round. At zero, the game saves your score and refreshes the leaderboard of the top 10 completed rounds. New accounts appear as **Player** followed by their account number. Scores from before accounts were added appear as **Guest**.

## Run locally on Windows

With PostgreSQL running, open PowerShell in this folder. The app defaults to the local `typing_game` database on port `5432` with the `postgres` user. These commands work with the local Scoop installation.

```powershell
python -m pip install -r requirements.txt
createdb -h 127.0.0.1 -U postgres typing_game
psql -h 127.0.0.1 -U postgres -d typing_game -v ON_ERROR_STOP=1 -f schema.sql
python main.py
```

Create the database once. Run `psql` again after a schema update. If your PostgreSQL uses different connection settings, set `DATABASE_URL` in PowerShell before running `python main.py`. For example, a password-based connection looks like `postgresql://postgres:YOUR_PASSWORD@127.0.0.1:5432/typing_game`.

Keep PowerShell open and visit the [sign-in page](http://127.0.0.1:8000/) in your browser. FastAPI serves the HTML and CSS from the files in this folder. The [FastAPI docs](http://127.0.0.1:8000/docs) show the available endpoints.

| Endpoint | What it does |
| --- | --- |
| `POST /signup` | Creates a player account from an email and password. |
| `POST /login` | Checks the email and password and signs the player in. |
| `POST /logout` | Signs the player out. |
| `POST /games` | Creates a round and returns its `id` and `seconds`. |
| `POST /games/{game_id}/score` | After three minutes, accepts `{"correct": 25, "wrong": 2}` and returns the score. |
| `GET /games/{game_id}/score` | Reads the saved score, including the letter counts and WPM. |
| `GET /leaderboard` | Lists the top 10 completed rounds. |

## Follow one round from the page to the database

```mermaid
flowchart LR
    A["HTML form or game"] -->|"You click or type"| B["JavaScript"]
    B -->|"fetch sends a request"| C["Python route in accounts.py or main.py"]
    C -->|"connect and run SQL"| D["PostgreSQL"]
    D -->|"Rows come back to Python"| C
    C -->|"JSON response"| B
    B -->|"Fill in the page"| A
```

If you know Python, start by reading a line like `@app.post("/games", status_code=201)` above `start_game()` in `main.py`. FastAPI uses that line to decide which Python function to run when the browser sends `POST /games`. A `GET` request reads a page or results. A `POST` request submits something, such as a login or a score. FastAPI turns a returned Python dictionary into JSON, a text format the browser can read. `201` is the successful response for creating something.

| What you do | Browser code | Python function | Database action |
| --- | --- | --- | --- |
| Create an account | `submitAccount()` in `trycatch.html` sends `POST /signup` | `signup()` in `accounts.py` | Insert a row into `players`. |
| Sign in | The same form sends `POST /login` | `login()` in `accounts.py` | Read `players` and insert a row into `sessions`. |
| Type the first character | `startRound()` in `typinggame.js` sends `POST /games` | `start_game()` in `main.py` | Insert a row into `typing_games`. |
| Finish the round | `saveScore()` sends `POST /games/{game_id}/score` | `save_score()` in `main.py` | Update the round with the two counts. |
| See the rankings | `loadLeaderboard()` sends `GET /leaderboard` | `leaderboard()` in `main.py` | Read up to ten completed rounds and their player names. |
| Sign out | The sign-out form handler sends `POST /logout` | `logout()` in `accounts.py` | Delete the session row. |

### 1. Open the page, sign up, and sign in

**`trycatch.html`** contains the account page and its JavaScript. The `<head>` sets the page title, text encoding, and mobile viewport, and links the CSS. The body has the Keyline header, a short description of the game, and `#account-form`. The form labels point to the `#email` and `#password` inputs. Attributes such as `required` and `minlength` let the browser check the form before it submits. `type="password"` hides the characters on screen. `#account-message` displays the result of the request.

The `<script>` uses `document.getElementById()` to get those HTML elements by their `id` values. `showForm()` switches the labels and button text between the two modes. `showMessage()` fills the message element and sets its error style. `form.addEventListener("submit", submitAccount)` tells the browser to run `submitAccount()` when the form is submitted.

`submitAccount()` uses `event.preventDefault()` so JavaScript can handle the submit. It reads `email.value` and `password.value`, disables the buttons while it waits, and sends the values with `fetch()`. `JSON.stringify()` converts the values into the request body. `Content-Type: application/json` tells Python how to read it. This is the request body for a sample account.

```json
{"email": "learner@example.test", "password": "practice-password"}
```

`await` waits for the current request or for its response body. On a successful signup, the form switches back to sign-in. On a successful login, the browser opens `/game`. If Python returns an error, `showMessage()` displays it below the inputs. The `finally` block re-enables the buttons after either outcome.

**`accounts.py`** receives those requests and serves the pages.

| Function | What to look for |
| --- | --- |
| `home_page()` and `game_page()` | `FileResponse` sends the matching HTML file. `RedirectResponse` sends an already signed-in player to `/game`, or sends a visitor without a session back to `/`. |
| `assets()` | Serves the stylesheet, game script, and logo requested under `/assets/`. The filename check limits this route to the listed files. |
| `data: dict` | Tells FastAPI to pass the submitted JSON to Python as a regular dictionary. `data.get("email")` reads the email field. |
| `signup()` | Trims and lowercases the email, checks the email and password, and uses `make_password_hash()` before the `INSERT INTO players`. `ON CONFLICT` handles an email that already exists, and `RETURNING id` tells Python whether a row was added. |
| `make_password_hash()` | Converts the password and salt to bytes, then runs Python's `hashlib.pbkdf2_hmac()` and returns the hash as text. The salt lets two players with the same password have different stored hashes. |
| `login()` | Looks up the account by email or legacy username. It hashes the entered password with the saved salt and compares the two hashes. A match creates a random session token, saves its hash in `sessions`, and sends the original token to the browser in the `typing_session` cookie. |
| `get_logged_in_user()` | Hashes the cookie token, finds the matching unexpired session, and uses `player_id` to get the player. `require_player()` in `main.py` calls this helper and returns `401` if the player needs to sign in. |
| `logout()` | Deletes the matching session from PostgreSQL and tells the browser to clear the cookie. |

The browser sends the cookie back with later requests to the app. That is how `POST /games` finds the same player. The cookie lasts seven days. `httponly=True` limits access to HTTP requests, and `samesite="lax"` limits cross-site use.

### 2. Type, watch the timer, and save the round

**`typinggame.html`** displays the game. The `<script ... defer>` line loads `typinggame.js` and waits until the HTML is ready. JavaScript uses these IDs to find the main elements.

| HTML ID | What JavaScript does with it |
| --- | --- |
| `passage` | `showPassage()` displays the practice text. The game listens for keyboard events on the page's `window`. |
| `time-result` and `time-progress` | `updateCountdown()` shows the remaining time as text and as a progress bar. |
| `correct-result`, `wrong-result`, and `wpm-result` | `handleTyping()` updates the counts. `updateCountdown()` estimates live WPM. `saveScore()` displays the final WPM from Python. |
| `game-status` and `play-again` | The script shows progress or error messages here and reveals Play again when the score is saved. The button reloads the page for a fresh round. |
| `leaderboard-rows`, `leaderboard-status`, and `retry-leaderboard` | `loadLeaderboard()` fills the table body and updates the loading or error message. The retry button calls it again. |
| `player-name` and `sign-out-form` | The leaderboard response supplies the player's display name. The form handler sends `POST /logout` and opens the sign-in page. |

**`typinggame.js`** starts with references to those elements and a few values it tracks as you play. `roundId` is the ID from PostgreSQL. `startingRound` lets the page wait for the first request to finish. `deadline` holds the end time, and `finished` marks a completed round. `correct` and `wrong` hold the current totals.

- `queueQuote()` fetches an optional extra quote and swaps curly quotation marks for keyboard-friendly ones. `extendPassage()` adds that quote or one of the built-in passages. `showPassage()` makes a `<span>` for each displayed character and gives it a CSS class. The passage stays on one line, and `scrollLeft` moves it horizontally to keep the current character in view.
- `window.addEventListener("keydown", handleTyping)` connects the keyboard to the game. `handleTyping()` adds each printable key to `typed` and removes its last character on Backspace. The first character calls `startRound()`. A `for` loop compares `typed[index]` with `passage[index]` and counts matches. Subtracting the matches from the number typed gives the error count.
- `requestJson()` is the shared `fetch()` call for game requests. It reads JSON after a successful response, and a `401` sends the browser to sign-in. A failed request goes to the calling function's `catch` block.
- `startRound()` sends `POST /games` and gets back a response such as `{"id": 7, "seconds": 180}`. It saves the ID and starts `setInterval(updateCountdown, 250)`, which runs the countdown function every quarter second. `performance.now()` measures milliseconds, so the round length is multiplied by 1,000 when calculating `deadline`.
- `updateCountdown()` subtracts the current time from `deadline` and converts the result back to seconds. It updates the display, progress bar, and live WPM. At zero it marks the round as finished, stops the interval, and calls `saveScore()`. `handleTyping()` ignores later keypresses until the player starts a new round.
- `saveScore()` puts the round ID in the URL and sends the two counts as JSON. A successful response provides the final WPM and triggers a leaderboard refresh. A failed save is retried after two seconds.
- `loadLeaderboard()` reads `/leaderboard`, clears the old table rows, and inserts cells for the rank, player, WPM, correct characters, and errors. The `wide-score` class lets the CSS hide the two count columns on narrow phones.
- The last lines of the file show the first passage, ask for an extra quote in the background, and load the initial leaderboard.

**`main.py`** handles the round requests. `app = FastAPI(...)` makes the app. `app.include_router(accounts.router)` registers the routes from `accounts.py` on the same app. `ROUND_SECONDS` sets the limit, and `MAX_INTEGER` is the largest value the database's score columns can store.

- `start_game()` asks `require_player()` who is signed in. `INSERT INTO typing_games (player_id)` creates the round for that player. PostgreSQL fills in `id` and `started_at`. `RETURNING id` lets Python send the ID and round length back to JavaScript.
- `save_score()` checks the ID and the two counts. `read_game()` loads only a row belonging to the signed-in player. Python checks `time_played.total_seconds()` against `ROUND_SECONDS`. Once enough time has passed, `UPDATE` writes the counts. If the row already has a score, the function returns that saved result. Zero is a valid score, and `None` means the score is pending.
- `read_game()` gets elapsed time using the database clock. `lock=True` adds SQL's `FOR UPDATE` so two save requests for the same round take turns. `check_game_id()` checks whether a round ID fits the database's range.
- `get_score()` reads a single saved score for that player. You can try it through `/docs` after a round has finished. The game page gets its score directly from the save response.
- `leaderboard()` uses `LEFT JOIN` to connect completed rounds to their players and keep earlier anonymous scores. `COALESCE` picks the first available name from an old username, a generated name such as `Player 12`, or `Guest`. `ORDER BY` puts more correct characters first, then fewer errors, then the earlier round ID. `LIMIT 10` caps the list.
- `format_score()` makes the dictionary sent back to the browser. Five correct characters count as one word. For example, 60 correct characters over three minutes is 12 words divided by three minutes, or 4 WPM.

For round 7, `POST /games/7/score` might send `{"correct": 60, "wrong": 4}`. PostgreSQL already has round 7 with its player and start time. The request fills in that row's two counts. The browser then receives the saved score.

```json
{"id": 7, "correct": 60, "wrong": 4, "seconds": 180, "wpm": 4}
```

A request with invalid inputs returns `422`. A missing sign-in returns `401`. A round that is missing or belongs to another player returns `404`. A score that is still pending returns `409`.

### 3. Find the connection and the saved data

**`database.py`** contains `connect()`. `os.environ.get()` reads `DATABASE_URL` and uses the local connection when the setting is absent. `psycopg.connect()` opens PostgreSQL. `row_factory=dict_row` makes a result row behave like a Python dictionary, so `game["id"]` reads the `id` column. In `db.execute()`, each `%s` is a place for a value from the separate tuple. `fetchone()` reads one result, and `fetchall()` reads the result list. The `with connect() as db:` block commits successful work, rolls back on an error, and closes the connection.

**`schema.sql`** creates the tables. `BEGIN` and `COMMIT` apply the setup as one transaction. The `ALTER TABLE` lines let an existing database add emails and link rounds to players while preserving older data.

| Table | What one row represents | Columns you can follow in the code |
| --- | --- | --- |
| `players` | One account | `id` identifies the player. `email` is the sign-in address. `salt` and `password_hash` are used in `login()`. `username` supports older accounts. |
| `sessions` | One successful sign-in | `token_hash` matches a hashed cookie. `player_id` points to `players.id`. `expires_at` decides when the session ends. |
| `typing_games` | One round | `id` identifies the round. `player_id` points to its owner. `started_at` comes from PostgreSQL when the round is created. `correct` and `wrong` are filled in when the score is saved. |

`PRIMARY KEY` gives each record a unique identifier. `REFERENCES` links one table to another. `UNIQUE` prevents duplicate email addresses, and the score checks only allow non-negative counts. WPM is calculated when the score is returned, using the saved correct count and round length.

### 4. Follow the visual styling and startup files

**`typinggame.css`** controls what both pages look like. `:root` holds the shared colors and fonts. The header, `.auth-layout`, `.auth-intro`, and `.auth-form` style the login screen. The button and input rules control spacing, focus, and status messages. `.practice-layout`, `.round-layout`, `.card`, and `.stats-card` position the game. `.typed-correct`, `.typed-wrong`, and `.current-letter` make the classes assigned by `showPassage()` visible. The table rules style the leaderboard. The `@media` rules stack the layout on smaller screens and reduce transitions for people who prefer less motion.

**`requirements.txt`** lists the three Python packages used by the app. FastAPI matches requests to Python functions. Psycopg talks to PostgreSQL. Uvicorn runs the web server. When you type `python main.py`, Python sets `__name__` to `"__main__"`, so the last two lines run Uvicorn with the FastAPI app.

## Logo credit

The lightning icon is from the [Typing Speed extension by sincerelyyyash](https://github.com/sincerelyyyash/typespeed). Its [MIT license notice](logo-license.txt) is included with the project.
