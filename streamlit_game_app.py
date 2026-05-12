import sqlite3
import hashlib
import random
import io
import math
import wave
import struct
import base64
from datetime import datetime

import streamlit as st

DB_PATH = "hangman_game.db"

WORDS = [
    "python",
    "streamlit",
    "database",
    "hangman",
    "developer",
    "computer",
    "puzzle",
    "project",
    "programming",
    "score",
    "keyboard",
    "network",
    "science",
    "student",
    "university",
]

MAX_WRONG_GUESSES = 6


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            score INTEGER NOT NULL,
            word TEXT NOT NULL,
            won INTEGER NOT NULL,
            wrong_guesses INTEGER NOT NULL,
            played_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
        """
    )

    conn.commit()
    conn.close()


# -----------------------------
# Password helpers
# -----------------------------
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()



def create_user(username: str, password: str):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, hash_password(password), datetime.utcnow().isoformat()),
        )
        conn.commit()
        return True, "User created successfully. You can now log in."
    except sqlite3.IntegrityError:
        return False, "That username already exists. Please choose another."
    finally:
        conn.close()



def authenticate_user(username: str, password: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, username, password_hash FROM users WHERE username = ?",
        (username,),
    )
    user = cur.fetchone()
    conn.close()

    if user and user["password_hash"] == hash_password(password):
        return {"id": user["id"], "username": user["username"]}
    return None


# -----------------------------
# Score helpers
# -----------------------------
def save_score(user_id: int, score: int, word: str, won: bool, wrong_guesses: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO scores (user_id, score, word, won, wrong_guesses, played_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, score, word, int(won), wrong_guesses, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()



def get_user_scores(user_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT score, word, won, wrong_guesses, played_at
        FROM scores
        WHERE user_id = ?
        ORDER BY played_at DESC
        """,
        (user_id,),
    )
    rows = cur.fetchall()
    conn.close()
    return rows



def get_best_score(user_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT MAX(score) AS best_score FROM scores WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return row["best_score"] if row and row["best_score"] is not None else None



def get_last_score(user_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT score FROM scores WHERE user_id = ? ORDER BY played_at DESC LIMIT 1",
        (user_id,),
    )
    row = cur.fetchone()
    conn.close()
    return row["score"] if row else None


# -----------------------------
# Sound helpers
# -----------------------------
def generate_tone(frequency=440, duration=0.25, volume=0.4, sample_rate=44100):
    num_samples = int(sample_rate * duration)
    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)

        for i in range(num_samples):
            value = int(volume * 32767.0 * math.sin(2 * math.pi * frequency * i / sample_rate))
            wav_file.writeframesraw(struct.pack("<h", value))

    return buffer.getvalue()



def play_sound(sound_type: str):
    if sound_type == "good":
        audio_bytes = generate_tone(frequency=880, duration=0.18) + generate_tone(frequency=1046, duration=0.22)
    else:
        audio_bytes = generate_tone(frequency=220, duration=0.30)

    audio_b64 = base64.b64encode(audio_bytes).decode()
    audio_html = f"""
        <audio autoplay>
            <source src="data:audio/wav;base64,{audio_b64}" type="audio/wav">
        </audio>
    """
    st.components.v1.html(audio_html, height=0)


# -----------------------------
# Game helpers
# -----------------------------
def init_session_state():
    defaults = {
        "user": None,
        "word": "",
        "guessed_letters": set(),
        "wrong_letters": set(),
        "game_over": False,
        "game_message": "",
        "current_score": None,
        "sound_to_play": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value



def start_new_game():
    st.session_state.word = random.choice(WORDS)
    st.session_state.guessed_letters = set()
    st.session_state.wrong_letters = set()
    st.session_state.game_over = False
    st.session_state.game_message = ""
    st.session_state.current_score = None
    st.session_state.sound_to_play = None



def get_display_word(word, guessed_letters):
    return " ".join([letter if letter in guessed_letters else "_" for letter in word])



def is_word_guessed(word, guessed_letters):
    return all(letter in guessed_letters for letter in set(word))



def calculate_score(won: bool, wrong_guesses: int):
    if not won:
        return 0
    return max(0, 100 - (wrong_guesses * 10))



def process_guess(user_id: int, letter: str):
    word = st.session_state.word
    guessed_letters = st.session_state.guessed_letters
    wrong_letters = st.session_state.wrong_letters

    if not letter or len(letter) != 1 or not letter.isalpha():
        return "Please enter a single letter from A to Z.", "warning"

    letter = letter.lower()

    if letter in guessed_letters or letter in wrong_letters:
        return f"You already guessed '{letter}'. Try a different letter.", "warning"

    if letter in word:
        guessed_letters.add(letter)
        st.session_state.sound_to_play = "good"

        if is_word_guessed(word, guessed_letters):
            st.session_state.game_over = True
            score = calculate_score(True, len(wrong_letters))
            st.session_state.current_score = score
            st.session_state.game_message = f"You won. The word was '{word}'. Your score is {score}."
            save_score(user_id, score, word, True, len(wrong_letters))
            return st.session_state.game_message, "success"

        return f"Correct. '{letter}' is in the word.", "success"

    wrong_letters.add(letter)
    st.session_state.sound_to_play = "bad"

    if len(wrong_letters) >= MAX_WRONG_GUESSES:
        st.session_state.game_over = True
        score = calculate_score(False, len(wrong_letters))
        st.session_state.current_score = score
        st.session_state.game_message = f"Game over. The word was '{word}'. Your score is {score}."
        save_score(user_id, score, word, False, len(wrong_letters))
        return st.session_state.game_message, "error"

    return f"Wrong guess. '{letter}' is not in the word.", "error"



def get_hangman_stage(wrong_count: int):
    stages = [
        """
         +---+
         |   |
             |
             |
             |
             |
        =========
        """,
        """
         +---+
         |   |
         O   |
             |
             |
             |
        =========
        """,
        """
         +---+
         |   |
         O   |
         |   |
             |
             |
        =========
        """,
        """
         +---+
         |   |
         O   |
        /|   |
             |
             |
        =========
        """,
        """
         +---+
         |   |
         O   |
        /|\\  |
             |
             |
        =========
        """,
        """
         +---+
         |   |
         O   |
        /|\\  |
        /    |
             |
        =========
        """,
        """
         +---+
         |   |
         O   |
        /|\\  |
        / \\  |
             |
        =========
        """,
    ]
    return stages[wrong_count]


# -----------------------------
# UI
# -----------------------------
def show_auth_screen():
    st.title("Hangman Game")
    st.subheader("Register or log in")

    tab1, tab2 = st.tabs(["Login", "Register"])

    with tab1:
        with st.form("login_form"):
            login_username = st.text_input("Username")
            login_password = st.text_input("Password", type="password")
            login_submit = st.form_submit_button("Log In")

        if login_submit:
            if not login_username or not login_password:
                st.error("Please enter both username and password.")
            else:
                user = authenticate_user(login_username.strip(), login_password)
                if user:
                    st.session_state.user = user
                    if not st.session_state.word:
                        start_new_game()
                    st.success(f"Welcome back, {user['username']}.")
                    st.rerun()
                else:
                    st.error("Invalid username or password.")

    with tab2:
        with st.form("register_form"):
            reg_username = st.text_input("Choose a username")
            reg_password = st.text_input("Choose a password", type="password")
            reg_submit = st.form_submit_button("Create Account")

        if reg_submit:
            if not reg_username or not reg_password:
                st.error("Please enter a username and password.")
            elif len(reg_password) < 4:
                st.error("Password should be at least 4 characters long.")
            else:
                ok, message = create_user(reg_username.strip(), reg_password)
                if ok:
                    st.success(message)
                else:
                    st.error(message)



def show_game_screen():
    user = st.session_state.user
    scores = get_user_scores(user["id"])
    last_score = get_last_score(user["id"])
    best_score = get_best_score(user["id"])

    st.title("Hangman Game")
    st.write(f"Logged in as: {user['username']}")

    top_col1, top_col2 = st.columns([1, 1])
    with top_col1:
        if st.button("New Game"):
            start_new_game()
            st.rerun()
    with top_col2:
        if st.button("Log Out"):
            st.session_state.user = None
            st.session_state.word = ""
            st.session_state.guessed_letters = set()
            st.session_state.wrong_letters = set()
            st.session_state.game_over = False
            st.session_state.game_message = ""
            st.session_state.current_score = None
            st.session_state.sound_to_play = None
            st.rerun()

    stat1, stat2, stat3 = st.columns(3)
    stat1.metric("Games Played", len(scores))
    stat2.metric("Last Score", last_score if last_score is not None else "No games yet")
    stat3.metric("Best Score", best_score if best_score is not None else "No games yet")

    if not st.session_state.word:
        start_new_game()

    st.markdown("### Word")
    st.markdown(f"## {get_display_word(st.session_state.word, st.session_state.guessed_letters)}")

    st.markdown("### Hangman")
    st.code(get_hangman_stage(len(st.session_state.wrong_letters)))

    st.write(f"Wrong guesses left: {MAX_WRONG_GUESSES - len(st.session_state.wrong_letters)}")
    st.write("Wrong letters:", ", ".join(sorted(st.session_state.wrong_letters)) if st.session_state.wrong_letters else "None")
    st.write("Correct letters:", ", ".join(sorted(st.session_state.guessed_letters)) if st.session_state.guessed_letters else "None")

    if st.session_state.sound_to_play:
        play_sound(st.session_state.sound_to_play)
        st.session_state.sound_to_play = None

    if not st.session_state.game_over:
        with st.form("guess_form"):
            guess = st.text_input("Enter one letter").strip()
            guess_submit = st.form_submit_button("Guess")

        if guess_submit:
            message, status = process_guess(user["id"], guess)
            if status == "success":
                st.success(message)
            elif status == "error":
                st.error(message)
            else:
                st.warning(message)
            st.rerun()
    else:
        if st.session_state.current_score == 0:
            st.error(st.session_state.game_message)
        else:
            st.success(st.session_state.game_message)
        st.info("Click 'New Game' to play again.")

    st.markdown("### How score works")
    st.write("If you win, score = 100 - 10 × wrong guesses. If you lose, score = 0.")

    st.markdown("### Previous scores")
    if scores:
        table_data = []
        for row in scores:
            table_data.append(
                {
                    "Score": row["score"],
                    "Word": row["word"],
                    "Result": "Win" if row["won"] == 1 else "Loss",
                    "Wrong Guesses": row["wrong_guesses"],
                    "Played At (UTC)": row["played_at"],
                }
            )
        st.dataframe(table_data, use_container_width=True)
    else:
        st.info("No saved scores yet. Play your first game.")



def main():
    st.set_page_config(page_title="Hangman Game", page_icon="🎮", layout="centered")
    init_db()
    init_session_state()

    if st.session_state.user is None:
        show_auth_screen()
    else:
        show_game_screen()


if __name__ == "__main__":
    main()
