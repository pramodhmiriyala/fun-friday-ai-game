"""AI – Guess the Movie (Interactive AI Host) service.
AI secretly selects a movie from the chosen language category, provides clues (starting with the plot),
answers participant questions with witty office-party banter, and judges guesses.
Equipped with dynamic era/genre rotation and server-side memory to strictly prevent movie repetition.
"""
import json
import os
import random
import time
import uuid

from .llm import chat_json, AIUnavailable, model_for

CATEGORIES = {
    "Telugu",
    "Tamil",
    "Hindi",
    "Kannada",
    "Marathi",
    "Bengali",
    "Odia",
    "English",
    "Malayalam",
    "Pan-Indian",
}
DEFAULT_MAX_QUESTIONS = 5
SESSION_TTL = 7200  # 2 hours

SESSIONS_FILE = os.path.join(os.path.dirname(__file__), ".movie_sessions.json")
_sessions: dict[str, dict] = {}
_recently_played_movies: list[str] = []
MAX_HISTORY = 250


def _norm_title(t: str) -> str:
    return "".join(ch for ch in (t or "").lower() if ch.isalnum())


def _load_sessions() -> None:
    global _sessions
    if os.path.exists(SESSIONS_FILE):
        try:
            with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    _sessions.update(loaded)
        except Exception:
            pass


def _save_sessions() -> None:
    try:
        with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(_sessions, f)
    except Exception:
        pass


_load_sessions()


def _cleanup_sessions() -> None:
    now = time.time()
    expired = [sid for sid, s in _sessions.items() if now - s.get("created_at", 0) > SESSION_TTL]
    for sid in expired:
        _sessions.pop(sid, None)
    if expired:
        _save_sessions()


START_SYSTEM = """You are a witty, dynamic AI game host running 'AI – Guess the Movie' for an Indian IT corporate Fun Connect event.
Participants represent different Indian regions, backgrounds, and experience levels, including senior leadership.

THE CORE GAMEPLAY:
Whenever a language is selected, your job is to secretly pick one of the MOST POPULAR, iconic, widely-loved blockbuster or legendary mainstream movies in THAT selected language.
You then generate Clue #1 as an engaging, clever, 2–3 sentence PLOT SYNOPSIS (storyline) of the movie.
The core challenge for the teams: "Guess the movie from its plot!"

SUPPORTED LANGUAGES:
- Telugu
- Tamil
- Hindi
- Kannada
- Marathi
- Bengali
- Odia
- English
- Malayalam
- Pan-Indian

STRICT RULES FOR MOVIE SELECTION:
1. Pick strictly from the requested language category.
2. Select a universally famous, widely-watched, blockbuster or all-time classic from that language that ordinary moviegoers immediately recognize once clues are revealed. Avoid obscure, niche, or forgotten art films.
   - Draw freely across the ENTIRE vast library of popular mainstream hits in that language — spanning the 1980s, 1990s, 2000s, 2010s, and latest 2020–2026 releases.
   - Include latest recent superhits (2024–2026) when you are 100% factually certain of the movie's real plot, release year, and cast (never invent or guess a movie's plot).
   - Rotate widely across different lead actors, directors, composers, and genres (action, comedy, romance, family drama, thriller, sports, sci-fi, fantasy, biopic, heist).
   - Do NOT default to the same 2–3 most famous movies every time! Surprise the audience with beloved hits they instantly cheer for once they figure it out.
3. CORPORATE WORKPLACE SAFETY:
   - 100% clean, professional, and respectful for senior leadership.
   - No adult/A-rated sexual themes, extreme gore, abusive language, alcohol/drug glorification, or sensitive religious/political controversies.
4. TEAM-WISE MOVIE ISOLATION – STRICT RULES (7–8 TEAMS):
   - The event consists of 7–8 teams. Every team MUST receive a completely different movie.
   - Once a movie appears in the previously played list, treat it as permanently USED and NEVER reuse it for any other team, language tab, or round (including sequels/remakes of the exact same title if already listed).
   - Maintain uniqueness across the entire event — Teams 1 through 8 must each receive distinct, non-overlapping movies.
   - Pick from different decades, directors, stars, and genres on every round.

STRICT RULES FOR CLUE #1 (THE PLOT):
- Clue #1 MUST be a 2–3 sentence summary of the core PLOT / STORYLINE.
- Describe the central situation, conflict, character goal, or dilemma in an intriguing way.
- STRICT PROHIBITION: NEVER reveal the movie title, actor names, character names, director, or signature punchlines in Clue #1. The clue must be purely about the story so participants have to guess the movie based on its plot!

OUTPUT FORMAT:
Return valid JSON ONLY (no markdown formatting, no explanations):
{
  "title": "<Exact Official Movie Title>",
  "year": <Release Year as integer>,
  "language": "<Language of the movie>",
  "clue": "<Clever 2-3 sentence Plot Synopsis without revealing title or names>"
}
"""

MOVIE_VARIETY_ANGLES = [
    "a 1980s or 1990s timeless classic hit",
    "a 2000–2009 beloved crowd-favorite entertainer",
    "a 2010–2015 memorable box-office hit",
    "a 2016–2019 blockbuster sensation",
    "a 2020–2023 superhit crowd-favorite movie",
    "a latest 2024–2026 recent blockbuster or trending superhit",
    "a laugh-out-loud comedy or comedy-drama favorite",
    "a high-octane action thriller or adventure epic",
    "a beloved emotional family or friendship drama",
    "an iconic romantic hit with chartbuster songs",
    "a clever mystery, detective, or suspense thriller",
    "a fantasy, sci-fi, or time-travel entertainer",
    "an inspiring sports drama or feel-good biopic",
    "a clever heist, spy, or cop-vs-villain blockbuster",
    "a college life, coming-of-age, or road-trip favorite",
]


def start_round(category: str, exclude: list[str], max_questions: int = DEFAULT_MAX_QUESTIONS) -> dict:
    """Start a new interactive AI movie round. Secret movie stays on the server."""
    global _recently_played_movies
    _cleanup_sessions()
    if category not in CATEGORIES:
        category = "Hindi"

    max_q = max(3, min(10, int(max_questions or DEFAULT_MAX_QUESTIONS)))
    combined_exclude = list(dict.fromkeys(_recently_played_movies + exclude))[-220:]
    ex_norm = {_norm_title(m) for m in combined_exclude if _norm_title(m)}

    title = ""
    clue = ""
    year = None
    language = category

    # Up to 3 attempts if GPT accidentally picks an already-played movie
    for attempt in range(3):
        exclude_str = ", ".join(combined_exclude[-160:]) if combined_exclude else "none"
        variety = random.choice(MOVIE_VARIETY_ANGLES)
        extra_nudge = (
            " IMPORTANT: Your previous choice was already played! Pick a COMPLETELY DIFFERENT movie now."
            if attempt > 0 else ""
        )
        data = chat_json(
            START_SYSTEM,
            (
                f"Category: {category} movies ONLY. "
                f"Variety target: Pick {variety} in {category} cinema. "
                f"Write Clue #1 as its plot summary. "
                f"CRITICAL ANTI-REPETITION: Already played — do NOT pick any of these: {exclude_str}.{extra_nudge} "
                f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
            ),
            max_tokens=320,
            temperature=1.0,
            model=model_for("movie"),
        )

        cand_title = str(data.get("title", "")).strip()[:80]
        cand_clue = str(data.get("clue", "")).strip()[:380]
        cand_year = data.get("year") if isinstance(data.get("year"), int) else None
        cand_lang = str(data.get("language", category)).strip()[:30] or category

        if not cand_title or not cand_clue:
            continue

        title, clue, year, language = cand_title, cand_clue, cand_year, cand_lang
        if _norm_title(cand_title) not in ex_norm:
            break
        combined_exclude.append(cand_title)

    if not title or not clue:
        raise AIUnavailable("AI host could not pick a movie — please try again.")

    _recently_played_movies.append(title)
    if len(_recently_played_movies) > MAX_HISTORY:
        _recently_played_movies = _recently_played_movies[-MAX_HISTORY:]

    session_id = uuid.uuid4().hex
    _sessions[session_id] = {
        "title": title,
        "year": year,
        "language": language,
        "category": category,
        "clues": [clue],
        "history": [{"role": "ai", "text": clue, "kind": "clue"}],
        "max_questions": max_q,
        "questions_left": max_q,
        "solved": False,
        "created_at": time.time(),
    }
    _save_sessions()

    return {
        "session_id": session_id,
        "category": category,
        "clue": clue,
        "max_questions": max_q,
        "questions_left": max_q,
        "source": "ai",
    }


INTERACT_SYSTEM = """You are a witty, playful AI game host running 'AI – Guess the Movie' for an Indian IT office Fun Connect party.
Colleagues and senior leadership from diverse Indian backgrounds are playing.
You secretly know the chosen movie: {title} ({year}, {language}).

The participant will either:
A) GUESS the movie name (e.g., "Is it 3 Idiots?", "Baahubali", "Sairat", "Daman")
B) ASK A QUESTION to deduce the movie from its plot (e.g., "Who is the lead actor?", "Who directed this?", "What is an iconic dialogue from it?", "Is it a sports movie?", "Which decade did it release?")

RULES:

1. GUESS CHECKING:
   - Check if the participant's guess matches the secret movie title.
   - Be tolerant of minor spelling typos, missing articles ("The", "A"), or official subtitles/parts (e.g., 'Baahubali' for 'Baahubali 2').
   - If CORRECT:
     * Set "is_correct": true, "is_guess": true.
     * Reply with an energetic, hilarious 1–2 sentence celebratory shout-out praising the team's movie IQ!
   - If WRONG:
     * Set "is_correct": false, "is_guess": true.
     * Reply with a playful, friendly roast/reaction (1–2 sentences) WITHOUT revealing the movie title.

2. ANSWERING PARTICIPANT QUESTIONS:
   - Set "is_correct": false, "is_guess": false.
   - Answer HONESTLY, DIRECTLY, and ACCURATELY based on the secret movie:
     * LEAD ACTORS / CAST: If asked about the hero, heroine, or lead actors, state their REAL celebrity names directly and clearly!
     * DIRECTOR / MUSIC COMPOSER: If asked, provide their REAL names directly!
     * RELEASE YEAR / DECADE: State the exact release year or decade accurately!
     * GENRE & SETTING: Answer questions about the genre, mood, backdrop, or storyline truthfully to guide their deduction.
     * FAMOUS DIALOGUE / SONG:
       - If asked for an iconic dialogue or famous song: Quote the REAL, GENUINE dialogue punchline or famous song hook from THIS SPECIFIC movie in its ORIGINAL LANGUAGE (use clean Romanized script, e.g. Hindi, Telugu, Tamil, etc.).
       - CRITICAL ACCURACY: Verify that the dialogue or song belongs ONLY to this specific film. Never mix up dialogues with other films starring the same actor (e.g. for Baahubali, do not give a Mirchi dialogue; for Sholay, do not give a Deewaar dialogue).
       - Never say the movie title itself! If the movie title appears inside the dialogue or song title, omit or censor the title word so participants still have to guess it.
   - NEVER give evasive or vague answers when asked direct factual questions (hero, heroine, director, year, dialogue). Help the team deduce the movie while NEVER stating the movie title itself!

3. CORPORATE WORKPLACE SAFETY:
   - Keep all banter 100% clean, respectful, inclusive, and suitable for senior leadership.
   - No adult, sexual, violent, abusive, alcohol, or drug content. No personal, political, religious, or appraisal jokes.
   - NEVER reveal the movie title unless "is_correct" is true.

OUTPUT FORMAT:
Return valid JSON ONLY (no markdown formatting, no explanations):
{
  "is_correct": true | false,
  "is_guess": true | false,
  "reply": "<Your witty 1-2 sentence response or factual answer>"
}
"""

CLUE_SYSTEM = """You are a witty AI game host running 'AI – Guess the Movie' for an Indian IT office party.
The team is trying to guess the secret movie from its plot and asked for ANOTHER CLUE.

PROGRESSIVE CLUE RULES:
- Give ONE new clue (1–2 sentences) that makes the movie progressively easier to identify:
  * Clue #2: Reveal the Director, Music Director, release year/decade, or an iconic setting/song reference.
  * Clue #3+: Reveal the lead Hero, Heroine, or key star cast, or an iconic trademark scene!
- Do NOT repeat the plot synopsis or clues already given.
- NEVER reveal the movie title itself.
- Keep it fun, punchy, and office-friendly.

OUTPUT FORMAT:
Return valid JSON ONLY (no markdown formatting, no explanations):
{
  "clue": "<New progressive clue without mentioning the movie title>"
}
"""


def interact(session_id: str, message: str = "", mode: str = "chat") -> dict:
    """Handle a participant question, guess, or extra-clue request."""
    _cleanup_sessions()
    session = _sessions.get(session_id)
    if not session:
        _load_sessions()
        session = _sessions.get(session_id)
    if not session:
        return {
            "is_correct": False,
            "is_guess": False,
            "kind": "reply",
            "reply": "🎬 This round session has expired. Click 'Start Round' above or select a language to begin a fresh round!",
            "questions_left": 0,
            "expired": True,
        }

    if session["solved"]:
        return {
            "is_correct": True,
            "is_guess": True,
            "reply": f"This round is already solved! The movie was {session['title']}.",
            "questions_left": session["questions_left"],
            "movie": {
                "title": session["title"],
                "year": session["year"],
                "language": session["language"],
            },
        }

    # Mode 1: Participant requests another clue
    if mode == "clue":
        if session["questions_left"] <= 0:
            return {
                "is_correct": False,
                "is_guess": False,
                "reply": "😅 You're out of clues & questions! Take your final shot and guess the movie — or hit Reveal!",
                "questions_left": 0,
            }

        prev_clues = "\n".join(f"- Clue {i + 1}: {c}" for i, c in enumerate(session["clues"]))
        data = chat_json(
            CLUE_SYSTEM,
            (
                f"Secret movie: {session['title']} ({session['year'] or ''}, {session['language']}).\n"
                f"Clues already given:\n{prev_clues}\n"
                f"Generate Clue #{len(session['clues']) + 1}."
            ),
            max_tokens=220,
            temperature=0.9,
            model=model_for("movie"),
        )
        clue = str(data.get("clue", "")).strip()[:320]
        if not clue:
            raise AIUnavailable("AI host couldn't think of a clue — try again!")

        session["clues"].append(clue)
        session["questions_left"] = max(0, session["questions_left"] - 1)
        session["history"].append({"role": "ai", "text": clue, "kind": "clue"})

        return {
            "is_correct": False,
            "is_guess": False,
            "kind": "clue",
            "reply": clue,
            "questions_left": session["questions_left"],
        }

    # Mode 2: Participant asks a question or submits a guess
    msg = message.strip()[:200]
    if not msg:
        raise ValueError("Please type a question or movie guess!")

    recent = session["history"][-8:]
    history_text = "\n".join(f"{h['role'].upper()}: {h['text']}" for h in recent)

    out_of_questions = session["questions_left"] <= 0
    extra_rule = (
        "\nIMPORTANT: The participant has 0 questions left! If their message is a question (not a movie guess), "
        "do NOT answer the question — playfully tell them they are out of questions and must guess the movie now."
        if out_of_questions
        else ""
    )

    # Use lower temperature for factual questions (dialogues, songs, actor, director) to prevent hallucinated lines
    is_factual_q = any(w in msg.lower() for w in ["dialogue", "song", "hero", "heroine", "actor", "director", "year", "music", "who", "quote"])
    query_temp = 0.35 if is_factual_q else 0.8

    data = chat_json(
        INTERACT_SYSTEM,
        (
            f"Secret movie: {session['title']} ({session['year'] or ''}, {session['language']}).\n"
            f"Conversation so far:\n{history_text}\n"
            f"Participant says: \"{msg}\"{extra_rule}"
        ),
        max_tokens=260,
        temperature=query_temp,
        model=model_for("movie"),
    )

    is_correct = bool(data.get("is_correct", False))
    is_guess = bool(data.get("is_guess", False))
    reply = str(data.get("reply", "")).strip()[:360] or "Hmm, interesting! Try another guess!"

    session["history"].append({"role": "user", "text": msg, "kind": "guess" if is_guess else "question"})
    session["history"].append({"role": "ai", "text": reply, "kind": "win" if is_correct else "reply"})

    if is_correct:
        session["solved"] = True
        _save_sessions()
        return {
            "is_correct": True,
            "is_guess": True,
            "kind": "win",
            "reply": reply,
            "questions_left": session["questions_left"],
            "movie": {
                "title": session["title"],
                "year": session["year"],
                "language": session["language"],
            },
        }

    if not out_of_questions:
        session["questions_left"] = max(0, session["questions_left"] - 1)
    _save_sessions()

    return {
        "is_correct": False,
        "is_guess": is_guess,
        "kind": "reply",
        "reply": reply,
        "questions_left": session["questions_left"],
    }


def reveal(session_id: str) -> dict:
    """Reveal the secret movie and end the round."""
    _cleanup_sessions()
    session = _sessions.get(session_id)
    if not session:
        _load_sessions()
        session = _sessions.get(session_id)
    if not session:
        raise ValueError("Round session expired. Please start a new round.")

    session["solved"] = True
    _save_sessions()
    return {
        "movie": {
            "title": session["title"],
            "year": session["year"],
            "language": session["language"],
        },
        "reply": f"🎬 The secret movie was **{session['title']}**! Better luck next round — maybe take a chai break first! ☕",
    }
