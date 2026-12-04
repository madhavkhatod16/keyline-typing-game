const passageDisplay = document.getElementById("passage");
const gameStatus = document.getElementById("game-status");
const timeDisplay = document.getElementById("time-result");
const progress = document.getElementById("time-progress");
const wpmDisplay = document.getElementById("wpm-result");
const correctDisplay = document.getElementById("correct-result");
const wrongDisplay = document.getElementById("wrong-result");
const playAgain = document.getElementById("play-again");

const practicePassages = [
    "Practice typing every day to improve your speed and accuracy. Keep a steady rhythm and take your time with each word.",
    "Learning JavaScript is fun when you build small interactive projects. Every line of code gives you another chance to learn.",
    "Keep practicing consistently and never stop learning new things. Small improvements add up when you give yourself time."
];

let passage = "";
let typed = "";
let nextQuote = "";
let passageIndex = Math.floor(Math.random() * practicePassages.length);
let roundId = null;
let startingRound = false;
let roundSeconds;
let deadline;
let timer;
let finished = false;
let correct = 0;
let wrong = 0;

async function queueQuote() {
    try {
        const response = await fetch("https://dummyjson.com/quotes/random");
        if (response.ok) {
            const data = await response.json();
            nextQuote = data.quote.replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/—/g, "-").replace(/\s+/g, " ").trim();
        }
    } catch {
        // The built-in passages keep the game playable without quotes from the internet.
    }
}

function extendPassage() {
    const next = nextQuote || practicePassages[passageIndex];
    passage += passage ? " " + next : next;
    if (nextQuote) {
        nextQuote = "";
        queueQuote();
    } else {
        passageIndex = (passageIndex + 1) % practicePassages.length;
    }
}

function showPassage(typed) {
    const first = Math.max(0, typed.length - 40);
    const last = Math.min(passage.length, typed.length + 140);
    const letters = document.createDocumentFragment();

    for (let index = first; index < last; index++) {
        const letter = document.createElement("span");
        letter.textContent = passage[index];
        if (index < typed.length) {
            letter.className = typed[index] === passage[index] ? "typed-correct" : "typed-wrong";
        } else if (index === typed.length) {
            letter.className = "current-letter";
        }
        letters.append(letter);
    }

    passageDisplay.replaceChildren(letters);
    const currentLetter = passageDisplay.querySelector(".current-letter");
    if (currentLetter) {
        passageDisplay.scrollLeft = Math.max(0, currentLetter.offsetLeft - passageDisplay.clientWidth / 3);
    }
}

async function requestJson(url, options) {
    const response = await fetch(url, options);
    if (response.status === 401) {
        window.location.replace("/");
        return null;
    }
    if (!response.ok) throw new Error("The game request failed.");
    return response.json();
}

async function startRound() {
    try {
        const round = await requestJson("/games", { method: "POST" });
        if (round === null) return false;

        roundId = round.id;
        roundSeconds = round.seconds;
        deadline = performance.now() + roundSeconds * 1000;
        progress.max = roundSeconds;
        timer = setInterval(updateCountdown, 250);
        gameStatus.textContent = "";
        return true;
    } catch {
        gameStatus.textContent = "Could not start the round. Type to try again.";
        return false;
    }
}

function updateCountdown() {
    const seconds = Math.max(0, Math.ceil((deadline - performance.now()) / 1000));
    const minutes = Math.floor(seconds / 60);
    timeDisplay.textContent = minutes + ":" + String(seconds % 60).padStart(2, "0");
    progress.value = seconds;

    const elapsed = roundSeconds - seconds;
    wpmDisplay.textContent = elapsed > 0 ? Math.round(correct * 12 / elapsed) : 0;
    if (seconds === 0) {
        finished = true;
        clearInterval(timer);
        saveScore();
    }
}

async function saveScore() {
    gameStatus.textContent = "Time’s up. Saving your score…";
    try {
        const score = await requestJson("/games/" + roundId + "/score", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ correct, wrong })
        });
        if (score === null) return;
        wpmDisplay.textContent = score.wpm;
        gameStatus.textContent = "Score saved.";
        playAgain.hidden = false;
        loadLeaderboard();
    } catch {
        gameStatus.textContent = "Could not save your score. Retrying…";
        setTimeout(saveScore, 2000);
    }
}

async function handleTyping(event) {
    if (finished || event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return;

    const key = event.key;
    if (key !== "Backspace" && key.length !== 1) return;
    if (key === " " && document.activeElement?.matches("button")) return;
    event.preventDefault();

    if (roundId !== null && performance.now() >= deadline) {
        updateCountdown();
        return;
    }

    if (key === "Backspace") {
        typed = typed.slice(0, -1);
    } else {
        typed += key;
    }

    if (roundId === null) {
        if (startingRound || typed === "") return;
        startingRound = true;
        const started = await startRound();
        startingRound = false;
        if (!started) return;
    }

    while (passage.length < typed.length + 80) {
        extendPassage();
    }

    correct = 0;
    for (let index = 0; index < typed.length; index++) {
        if (typed[index] === passage[index]) correct++;
    }
    wrong = typed.length - correct;
    correctDisplay.textContent = correct;
    wrongDisplay.textContent = wrong;
    showPassage(typed);
}

window.addEventListener("keydown", handleTyping);
playAgain.addEventListener("click", () => window.location.reload());

const leaderboardRows = document.getElementById("leaderboard-rows");
const leaderboardStatus = document.getElementById("leaderboard-status");
const retryLeaderboard = document.getElementById("retry-leaderboard");

async function loadLeaderboard() {
    leaderboardStatus.textContent = "Loading scores…";
    retryLeaderboard.hidden = true;

    try {
        const board = await requestJson("/leaderboard");
        if (board === null) return;
        document.getElementById("player-name").textContent = board.username;

        leaderboardRows.replaceChildren();
        let rank = 1;
        for (const score of board.scores) {
            const row = leaderboardRows.insertRow();
            row.insertCell().textContent = rank;
            row.insertCell().textContent = score.username;
            row.insertCell().textContent = score.wpm;
            const correctCell = row.insertCell();
            correctCell.className = "wide-score";
            correctCell.textContent = score.correct;
            const wrongCell = row.insertCell();
            wrongCell.className = "wide-score";
            wrongCell.textContent = score.wrong;
            rank++;
        }
        leaderboardStatus.textContent = board.scores.length ? "" : "Finish a round to put the first score on the board.";
    } catch {
        leaderboardStatus.textContent = "Could not load the leaderboard.";
        retryLeaderboard.hidden = false;
    }
}

retryLeaderboard.addEventListener("click", loadLeaderboard);

document.getElementById("sign-out-form").addEventListener("submit", async event => {
    event.preventDefault();
    try {
        const response = await fetch("/logout", { method: "POST" });
        if (!response.ok) throw new Error("Sign-out failed.");
        window.location.replace("/");
    } catch {
        gameStatus.textContent = "Could not sign out. Try again.";
    }
});

extendPassage();
extendPassage();
showPassage("");
queueQuote();
loadLeaderboard();
