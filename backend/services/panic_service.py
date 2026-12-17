"""Tongue Twister Defuse service — generates famous, classic English tongue twisters.
Teams must repeat the famous tongue twister 3 times fast within 15 seconds before the timer runs out!
"""
import random
import time
from .llm import chat_json, model_for

_recent_tasks: list[str] = []
MAX_HISTORY = 160


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


SYSTEM = """You generate world-famous, classic, beloved English Tongue Twisters for a corporate team event game called 'Tongue Twister Defuse'.
A team player has 15 SECONDS to speak the given famous English tongue twister CLEARLY 3 TIMES IN A ROW!

CRITICAL RULES:
- ONLY FAMOUS CLASSIC ENGLISH TONGUE TWISTERS: Pick universally recognized, famous, popular English tongue twisters that people love, recognize, and stumble over when saying 3 times in 15 seconds (1 crisp sentence, 6 to 15 words).
- Vary the starting letters and sounds widely across every batch (S/SH, P/B, T/TH, R/L, W/WH, C/K, F/V, B/D, M/N, etc.) — never repeat the same few clichés!
- NO Hindi/desi phrases.
- NO tech or developer jargon.
- 100% clean, workplace-friendly English.
- TEAM-WISE ISOLATION (7–8 TEAMS): Every team must receive completely unique tongue twisters. NEVER repeat or rephrase any tongue twister from the previously played list.
- Format every task starting with: Say 3 times fast: '<tongue twister>'
- Category type is always: "Famous English Twister".
- Icon/emoji is: "🌪️".

Return JSON ONLY:
{
  "tasks": [
    {
      "task": "Say 3 times fast: '<tongue twister>'",
      "type": "Famous English Twister",
      "emoji": "🌪️"
    }
  ]
}
"""

FAMOUS_ENGLISH_TWISTERS = [
    {"task": "Say 3 times fast: 'Peter Piper picked a peck of pickled peppers'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'She sells seashells by the seashore'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'How much wood would a woodchuck chuck if a woodchuck could chuck wood?'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Betty Botter bought some butter, but she said the butter was bitter'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'I saw Susie sitting in a shoeshine shop'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'A proper cup of coffee from a proper copper coffee pot'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Fuzzy Wuzzy was a bear, Fuzzy Wuzzy had no hair, Fuzzy Wuzzy wasn't fuzzy, was he?'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Which witch wished which wicked wish?'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Six sleek swans swam swiftly southwards'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'If a dog chews shoes, whose shoes does he choose?'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Fred fed Ted bread, and Ted fed Fred bread'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'We surely shall see the sun shine soon'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Can you can a can as a canner can can a can?'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Unique New York, unique New York, you know you need unique New York'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Near an ear, a nearer ear, a nearly eerie ear'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Lesser leather never weathered wetter weather better'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'I thought a thought, but the thought I thought wasn't the thought I thought I thought'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Red lorry, yellow lorry, red lorry, yellow lorry'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Eleven benevolent elephants playing proudly'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Four fine fresh fish for you freshly fried'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Give papa a cup of proper coffee in a copper coffee cup'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Toy boat, toy boat, toy boat, tiny toy boat'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Green glass globes glow greenly'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'A big black bug bit a big black bear'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Thirty-three thirsty, thundering thoroughbreds thumped Mr. Thurber on Thursday'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Truly rural, truly rural, truly rural'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Seven slick slimy snakes slowly sliding southward'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Stupid superstition, stupid superstition, stupid superstition'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Irish wristwatch, Swiss wristwatch, Irish wristwatch'", "type": "Famous English Twister", "emoji": "🌪️"},
    {"task": "Say 3 times fast: 'Two tried and true tridents tied tightly together'", "type": "Famous English Twister", "emoji": "🌪️"},
]


def generate_tasks(count: int, exclude: list[str]) -> tuple[list[dict], str]:
    global _recent_tasks
    combined_exclude = list(dict.fromkeys(_recent_tasks + exclude))[-120:]
    ex_norm = {_norm(x) for x in combined_exclude if _norm(x)}
    ex = " | ".join(combined_exclude[-80:]) or "none"

    letter_focus = random.choice([
        "B, P, and R/L sounds",
        "S, SH, and Z sounds",
        "T, TH, and D sounds",
        "C, K, and W/WH sounds",
        "F, V, G, and M/N sounds",
    ])

    try:
        data = chat_json(
            SYSTEM,
            (
                f"Pick {count} unique, famous classic English tongue twisters (leaning toward {letter_focus} and varied rhythms) suitable for 3 fast repetitions in 15 seconds. "
                f"NO tech jargon, NO Hindi/desi words. "
                f"CRITICAL ANTI-REPETITION: Do NOT repeat ANY of these previously played twisters: {ex}. "
                f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
            ),
            max_tokens=140 * count + 140,
            model=model_for("panic"),
        )
        out = []
        for t in data.get("tasks", []):
            task = str(t.get("task", "")).strip()[:200]
            nt = _norm(task)
            if not task or not nt or nt in ex_norm:
                continue
            ex_norm.add(nt)
            out.append({
                "task": task,
                "type": "Famous English Twister",
                "emoji": "🌪️",
            })
            _recent_tasks.append(task)

        if len(_recent_tasks) > MAX_HISTORY:
            _recent_tasks = _recent_tasks[-MAX_HISTORY:]

        if len(out) >= min(count, 2):
            return out[:count], "ai"
    except Exception:
        pass

    # Built-in famous English pool fallback
    available = [t for t in FAMOUS_ENGLISH_TWISTERS if _norm(t["task"]) not in ex_norm]
    if not available:
        available = list(FAMOUS_ENGLISH_TWISTERS)
    random.shuffle(available)
    picked = available[:count]
    for p in picked:
        _recent_tasks.append(p["task"])
    if len(_recent_tasks) > MAX_HISTORY:
        _recent_tasks = _recent_tasks[-MAX_HISTORY:]
    return picked, "builtin"
