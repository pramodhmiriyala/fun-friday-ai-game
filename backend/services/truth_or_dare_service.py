"""AI Truth or Dare (Virtual Meeting Edition) service.
Simple, punchy, 1-SENTENCE questions & challenges for online video calls (Teams/Zoom/Meet).
100% sitting-at-desk/webcam/mic friendly. Zero dancing, zero walking across a room.
"""
import random
import threading
import time
from .llm import chat_json, model_for

# Server-side history across sessions so questions never repeat
_recent_truths: list[str] = []
_recent_dares: list[str] = []
MAX_HISTORY = 160

# Background prefetch buffers for instantaneous (<10ms) zero-latency responses
_truth_pool: list[str] = []
_dare_pool: list[str] = []
_pool_lock = threading.Lock()
_refilling_truth = False
_refilling_dare = False
POOL_TARGET = 3


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def chat_json_fast(system: str, user: str, model_name: str, timeout_sec: float = 4.5, max_tokens: int = 100) -> dict:
    """Fast call with strict timeout so live games never lag or freeze."""
    return chat_json(system, user, max_tokens=max_tokens, model=model_name, timeout=timeout_sec)


TRUTH_THEMES = [
    "hilarious work-from-home multitasking or background surprises",
    "funny video-call mute/camera blunders or poker-face moments",
    "guilty snacking, chai/coffee addictions, or lunch habits during work",
    "funny coding, copy-paste, or accidental chat-message moments",
    "morning standup excuses, snoozing alarms, or calendar-dodging tricks",
    "weekend binge habits, travel dreams, or quirky personal superstitions",
    "childhood mischief, school/college nostalgia, or funny first-job memories",
    "funny smartphone, WhatsApp group, or online-shopping habits",
    "unpopular food, movie, or cricket opinions that spark friendly laughs",
    "relatable Friday 5 PM rituals or Monday morning survival habits",
]

DARE_THEMES = [
    "doing a funny voice accent, news anchor, or radio DJ intro on mic",
    "creative webcam mime or facial-expression challenge sitting at desk",
    "playful chat-typing challenge (backwards, emoji story, or elbow typing)",
    "quick 15-second dramatic speech, movie trailer voice, or apology to a desk item",
    "playful sound-effect imitation (ringtone, cricket crowd, rain, or GPS voice)",
    "wordplay challenge (rhyming, speaking without a letter, or rapid alphabet backwards)",
    "fun camera prop challenge (show nearest desk item as a museum artifact or luxury item)",
    "10-second poker-face, slow-motion reaction, or hilarious made-up fun fact",
    "quick musical challenge (hum a famous tune or sing a nursery rhyme dramatically)",
    "mini improv roleplay (enthusiastic sports commentator or excited weather forecaster)",
]


def _refill_truth():
    global _refilling_truth
    with _pool_lock:
        if len(_truth_pool) >= POOL_TARGET or _refilling_truth:
            return
        _refilling_truth = True

    def _worker():
        global _refilling_truth
        try:
            while True:
                with _pool_lock:
                    if len(_truth_pool) >= POOL_TARGET:
                        break
                    ex_list = (_recent_truths + _truth_pool)[-80:]
                ex_str = " | ".join(ex_list) if ex_list else "none"
                theme = random.choice(TRUTH_THEMES)
                data = chat_json_fast(
                    TRUTH_SYSTEM,
                    (
                        f"Generate 1 brand-new, original, super short (under 14 words) virtual meeting truth question. "
                        f"Theme angle: {theme}. "
                        f"STRICTLY AVOID repeating or rephrasing: {ex_str}. "
                        f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
                    ),
                    model_name=model_for("truth"),
                    timeout_sec=8.0,
                    max_tokens=90,
                )
                prompt = str(data.get("question") or data.get("prompt", "")).strip()[:140]
                if not prompt:
                    break
                with _pool_lock:
                    existing_norm = {_norm(x) for x in (_truth_pool + _recent_truths)}
                    if _norm(prompt) not in existing_norm:
                        _truth_pool.append(prompt)
                    else:
                        break
        except Exception:
            pass
        finally:
            with _pool_lock:
                _refilling_truth = False

    threading.Thread(target=_worker, daemon=True).start()


def _refill_dare():
    global _refilling_dare
    with _pool_lock:
        if len(_dare_pool) >= POOL_TARGET or _refilling_dare:
            return
        _refilling_dare = True

    def _worker():
        global _refilling_dare
        try:
            while True:
                with _pool_lock:
                    if len(_dare_pool) >= POOL_TARGET:
                        break
                    ex_list = (_recent_dares + _dare_pool)[-80:]
                ex_str = " | ".join(ex_list) if ex_list else "none"
                theme = random.choice(DARE_THEMES)
                data = chat_json_fast(
                    DARE_SYSTEM,
                    (
                        f"Generate 1 brand-new, original, super short (under 14 words) webcam/mic virtual meeting dare. "
                        f"NO dancing! Desk only. Theme angle: {theme}. "
                        f"STRICTLY AVOID repeating or rephrasing: {ex_str}. "
                        f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
                    ),
                    model_name=model_for("dare"),
                    timeout_sec=8.0,
                    max_tokens=90,
                )
                prompt = str(data.get("prompt") or data.get("question", "")).strip()[:140]
                if not prompt:
                    break
                with _pool_lock:
                    existing_norm = {_norm(x) for x in (_dare_pool + _recent_dares)}
                    if _norm(prompt) not in existing_norm:
                        _dare_pool.append(prompt)
                    else:
                        break
        except Exception:
            pass
        finally:
            with _pool_lock:
                _refilling_dare = False

    threading.Thread(target=_worker, daemon=True).start()


def refill_pools():
    """Called at startup to pre-warm both Truth and Dare pools for instant spins."""
    _refill_truth()
    _refill_dare()


TRUTH_SYSTEM = """You generate genuinely hilarious, original, relatable 1-SENTENCE 'TRUTH' questions for an Indian IT corporate virtual meeting (Teams/Zoom).
Audience: Indian software engineers, QA, leads, and tech managers on webcam.

RULES:
- Invent a FRESH, clever, laughter-inducing question every time — never recycle clichés!
- Keep it super relatable: virtual meeting moments, WFH quirks, food/chai habits, coding moments, college/childhood fun, weekend habits, or harmless everyday confessions.
- EXACTLY ONE SHORT SENTENCE: Under 14 words!
- 100% workplace-safe and respectful (no salary, appraisals, managers/HR jokes, politics, religion, alcohol/drugs, or embarrassing personal secrets).

Return JSON only:
{
  "category": "Truth",
  "question": "<Your original 1-sentence question>"
}
"""

DARE_SYSTEM = """You generate hilarious, original, playful 1-SENTENCE 'DARE' challenges for a corporate virtual meeting (Teams/Zoom).
Audience: Professionals sitting at their desks on webcam and mic.

CRITICAL VIRTUAL MEETING RULES:
- 100% DESK & WEBCAM/MIC ONLY: Sitting in chair.
- STRICT PROHIBITION: NEVER ask anyone to leave their desk, dance, run, or do anything impolite or unsafe for senior leadership.
- EXACTLY ONE SHORT SENTENCE: Under 14 words!
- Invent a FRESH dare every time! Draw widely across accents, voice imitations, chat-typing challenges, dramatic mini-speeches, facial mimes, desk-prop improv, quick wordplay, and sound effects.

Return JSON only:
{
  "category": "Dare",
  "prompt": "<Your original 1-sentence desk/mic dare>"
}
"""

# Emergency offline fallback only if OpenAI is unreachable (30 truths + 30 dares)
POPULAR_BUILTIN_TRUTHS = [
    "What's the funniest blunder you made at work and silently resolved before anyone noticed?",
    "Have you ever claimed your mic is broken just to dodge giving a sudden update?",
    "What is the funniest excuse you gave when you overslept a morning standup?",
    "Have you ever attended a virtual call from bed while pretending you're at your desk?",
    "Have you ever said 'Can you hear me?' solely to buy 15 seconds to think?",
    "What is one buzzword you constantly use without knowing what it actually means?",
    "Have you ever nodded intensely on camera while having zero clue what was discussed?",
    "Have you ever browsed food delivery apps during a serious project retrospective?",
    "What is the longest you've stared at a bug before realizing you didn't save the file?",
    "Have you ever said 'Let's take this offline' just because you had no answer?",
    "Who in this meeting has the most believable fake smile during stressful calls?",
    "Have you ever pushed code on Friday evening and immediately shut down your laptop?",
    "What's the most embarrassing message you accidentally sent to the wrong project channel?",
    "Have you ever typed 'Haha' in chat with a completely expressionless face?",
    "Have you ever opened a meeting link and secretly prayed nobody else joined?",
    "What is your biggest pet peeve during online team video calls?",
    "Have you ever pretended your internet lagged to get out of an awkward question?",
    "What's the strangest snack you've eaten while on an unmuted team call?",
    "What is the weirdest food combination you secretly love eating?",
    "Have you ever forgotten someone's name right after they introduced themselves twice?",
    "What's the funniest autocorrect fail you ever sent to a colleague?",
    "How many browser tabs do you secretly have open right now?",
    "Have you ever rehearsed your two-sentence standup update five times before unmuting?",
    "What is the most useless talent you are weirdly proud of?",
    "Have you ever clapped or laughed on mute and realized nobody saw or heard you?",
    "What is the funniest nickname your friends or family call you?",
    "Have you ever Googled how to spell a super simple English word?",
    "If you could teleport anywhere for lunch today, where would you go?",
    "What's the most dramatic thing you've done when your Wi-Fi dropped mid-sentence?",
    "Which emoji do you overuse the most in office chat?",
]

POPULAR_BUILTIN_DARES = [
    "Send the funniest animal GIF you can find in the team chat right now!",
    "Talk in a posh British accent for the next 20 seconds on mic!",
    "Wear your glasses or sunglasses upside down on webcam with a serious face for 1 round!",
    "Say the entire English alphabet backwards from Z to P as fast as possible!",
    "Type a 4-word greeting in the team chat using only your elbow or knuckle!",
    "Give an emotional 15-second Oscar speech thanking Google, StackOverflow, and Ctrl+Z!",
    "Tell the team one ridiculous made-up fact and try to convince everyone it's 100% real!",
    "Imitate the default ringtone of an iPhone or Nokia loudly on mic for 10 seconds!",
    "Do your best high-energy radio DJ station intro for our team call on mic!",
    "Mime drinking a cup of burning hot tea using only silent facial expressions on webcam!",
    "Speak in rhymes for the next 20 seconds whenever you talk on mic!",
    "Describe your job title in 10 seconds without using any tech or corporate words!",
    "Hold a totally emotionless poker face while the team tries to make you laugh for 10s!",
    "Make up a funny 2-line rap about working from home on mic in 10 seconds!",
    "Sing your favorite nursery rhyme in an intense rockstar voice for 10 seconds!",
    "Say your first and last name backwards 3 times quickly without fumbling on mic!",
    "Pitch the nearest item on your desk as a priceless museum artifact in 15 seconds!",
    "Give a dramatic movie-trailer voiceover about Monday morning standups in 12 seconds!",
    "Type a sentence in team chat with your eyes closed and hit send without fixing typos!",
    "Narrate your own actions in third-person sports commentary style for 15 seconds!",
    "Imitate a flight captain making a funny pre-flight announcement for this meeting!",
    "Spell the word 'CONGRATULATIONS' backwards on mic without writing it down!",
    "Give a 10-second breaking news report about the weather right outside your window!",
    "Send a 5-emoji story in chat and let the team guess what movie it is!",
    "Act like your video call is buffering in slow motion for 10 seconds on webcam!",
    "Hum any super famous song for 10 seconds until someone on the call guesses it!",
    "Compliment your laptop charger dramatically like a Shakespeare actor for 12 seconds!",
    "Count from 1 to 20 skipping every multiple of 3 as fast as you can on mic!",
    "Deliver a 10-second enthusiastic cooking-show tutorial on how to make instant noodles!",
    "Speak like a friendly robot giving a 10-second status update on mic!",
]


def get_truth(exclude: list[str]) -> tuple[dict, str]:
    global _recent_truths
    combined_exclude = list(dict.fromkeys(_recent_truths + exclude))[-140:]
    ex_norm = {_norm(x) for x in combined_exclude if _norm(x)}

    # 1. Check background prefetch pool for instant (<1ms) response
    with _pool_lock:
        for idx, item in enumerate(_truth_pool):
            if _norm(item) not in ex_norm:
                prompt = _truth_pool.pop(idx)
                _recent_truths.append(prompt)
                if len(_recent_truths) > MAX_HISTORY:
                    _recent_truths = _recent_truths[-MAX_HISTORY:]
                _refill_truth()
                return {"prompt": prompt, "category": "Truth", "type": "truth"}, "ai"

    ex_str = " | ".join(combined_exclude[-80:]) if combined_exclude else "none"
    theme = random.choice(TRUTH_THEMES)

    try:
        data = chat_json_fast(
            TRUTH_SYSTEM,
            (
                f"Generate 1 brand-new, super short (under 14 words) virtual meeting truth question. "
                f"Theme angle: {theme}. "
                f"STRICTLY AVOID repeating or rephrasing: {ex_str}. "
                f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
            ),
            model_name=model_for("truth"),
            timeout_sec=4.5,
        )
        prompt = str(data.get("question") or data.get("prompt", "")).strip()[:140]
        if prompt and _norm(prompt) not in ex_norm:
            _recent_truths.append(prompt)
            if len(_recent_truths) > MAX_HISTORY:
                _recent_truths = _recent_truths[-MAX_HISTORY:]
            _refill_truth()
            return {"prompt": prompt, "category": "Truth", "type": "truth"}, "ai"
    except Exception:
        pass

    _refill_truth()
    available = [t for t in POPULAR_BUILTIN_TRUTHS if _norm(t) not in ex_norm]
    if not available:
        available = POPULAR_BUILTIN_TRUTHS
    prompt = random.choice(available)
    _recent_truths.append(prompt)
    if len(_recent_truths) > MAX_HISTORY:
        _recent_truths = _recent_truths[-MAX_HISTORY:]
    return {"prompt": prompt, "category": "Truth", "type": "truth"}, "builtin"


def get_dare(exclude: list[str]) -> tuple[dict, str]:
    global _recent_dares
    combined_exclude = list(dict.fromkeys(_recent_dares + exclude))[-140:]
    ex_norm = {_norm(x) for x in combined_exclude if _norm(x)}

    # 1. Check background prefetch pool for instant (<1ms) response
    with _pool_lock:
        for idx, item in enumerate(_dare_pool):
            if _norm(item) not in ex_norm:
                prompt = _dare_pool.pop(idx)
                _recent_dares.append(prompt)
                if len(_recent_dares) > MAX_HISTORY:
                    _recent_dares = _recent_dares[-MAX_HISTORY:]
                _refill_dare()
                return {"prompt": prompt, "category": "Dare", "type": "dare"}, "ai"

    ex_str = " | ".join(combined_exclude[-80:]) if combined_exclude else "none"
    theme = random.choice(DARE_THEMES)

    try:
        data = chat_json_fast(
            DARE_SYSTEM,
            (
                f"Generate 1 brand-new, super short (under 14 words) webcam/mic virtual meeting dare. "
                f"NO dancing! Desk/mic only. Theme angle: {theme}. "
                f"STRICTLY AVOID repeating or rephrasing: {ex_str}. "
                f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
            ),
            max_tokens=90,
            model_name=model_for("dare"),
            timeout_sec=4.5,
        )
        prompt = str(data.get("prompt") or data.get("question", "")).strip()[:140]
        if prompt and _norm(prompt) not in ex_norm:
            _recent_dares.append(prompt)
            if len(_recent_dares) > MAX_HISTORY:
                _recent_dares = _recent_dares[-MAX_HISTORY:]
            _refill_dare()
            return {"prompt": prompt, "category": "Dare", "type": "dare"}, "ai"
    except Exception:
        pass

    _refill_dare()
    available = [d for d in POPULAR_BUILTIN_DARES if _norm(d) not in ex_norm]
    if not available:
        available = POPULAR_BUILTIN_DARES
    prompt = random.choice(available)
    _recent_dares.append(prompt)
    if len(_recent_dares) > MAX_HISTORY:
        _recent_dares = _recent_dares[-MAX_HISTORY:]
    return {"prompt": prompt, "category": "Dare", "type": "dare"}, "builtin"
