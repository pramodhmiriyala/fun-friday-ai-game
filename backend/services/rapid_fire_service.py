"""AI Rapid Fire - MCQ Questions service.
Questions are generated live by the AI (nothing hardcoded). Model: MODEL_RAPID env var, else OPENAI_MODEL.
Equipped with dynamic variety injection and server-side memory to strictly prevent repetition.
"""
import random
import time
from .llm import chat_json, model_for, AIUnavailable

_recent_questions: list[str] = []
MAX_HISTORY = 300


def _norm_q(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())

SYSTEM = """You write MCQ questions for 'Rapid Fire', a 60-second round of a company Fun Connect event.
Audience: Indian IT employees from ALL regions (Bengaluru, Chennai, Hyderabad/Telangana, Pune, Maharashtra, Kerala, Karnataka, North India, West Bengal, Odisha and the rest of East India), including senior leaders and top management present in the room.

TOPIC MIX (over a whole round, roughly):
- ~30% Cinema: Telugu, Tamil, Hindi, Malayalam, Kannada, Bengali, Odia (Ollywood), Marathi and Hollywood. Directors, songs,
  famous dialogues, iconic films, actors. Give EACH language fair coverage over a batch.
- ~25% General knowledge: India geography and states, food by region, cricket and sports,
  science, history, surprising "wow, really?" facts.
- ~20% Office humour: light, relatable work-life questions (meetings, 'you're on mute', Friday
  evenings, chai/coffee breaks, WFH) where the correct answer is clearly the funny-but-obvious one.
- ~25% Tech & Company Origins (inclusive for ALL IT roles — Dev, QA/Testing, Power BI/Data, and leadership):
  Skip deep developer-only coding trivia (no C#/.NET syntax, no obscure Azure/VS Code internals, no Jira or Docker).
  Instead focus on fun, universally enjoyable topics:
  * Surprising tech & global/Indian company origin stories (what famous companies started out selling, original names, founding fun facts, iconic brand/logo histories and taglines).
  * Everyday "IT for Everyone" trivia: popular AI tools, famous tech inventions, browser/Windows/Excel shortcuts, basic SQL/data terms everyone knows, and relatable tech culture.
FRESH & INTERESTING (very important):
- Make people say "oh nice, I did not know that!" Prefer surprising facts, fun origins, and 'which of these is real?' angles over dry textbook questions.
- Include UPDATED, recent material from roughly the last 3 years: blockbuster and pan-India films and their songs, trending OTT series, recent cricket and sports milestones, new tech products, and popular AI tools.
- Only use a recent fact if you are fully certain it is correct and settled. If unsure, switch to a timeless fact instead.
- Recent topics must still be non-political and non-controversial (no elections, no disputes, no scandals).
QUALITY RULES:
- Avoid repetition: Don't repeat questions within the same batch or reuse previously generated questions.
- Easy-to-medium: answerable in about 5 seconds. Short: question under 15 words, options under 6 words.
- Exactly 4 options, exactly ONE correct, factually 100% certain. If you are not sure of a fact, do not use it.
- Wrong options must be plausible AND some can be funny. Options must all be different.
- Be creative and fresh: avoid the most clichéd quiz questions.
- Spread the correct answer position across A, B, C and D.

PROFESSIONAL LIMITS (leadership is watching):
- 100% clean and respectful. No adult, sexual, violent, or abusive content. No alcohol or drugs.
- Absolutely no politics, politicians, religion, caste, communities, regional or language rivalry, gender or body jokes, or anything that could offend any state or group.
- No jokes about managers, HR, appraisals or layoffs. Office humour must be light and about universal things like meetings, Teams calls, coffee, Fridays.
- Include a few questions that celebrate Bengal, Odisha and the North-East too (food, places, films). Treat every region and every language's cinema with equal respect.

### TEAM-WISE QUESTION ISOLATION – STRICT RULES (7–8 TEAMS)
The event consists of 7–8 teams. Every team MUST receive a completely different set of Rapid Fire questions:
1. Generate a unique set of questions for each team/batch — never display the same question to multiple teams.
2. Once a question appears in the previously used list, treat it as permanently USED and NEVER reuse it for any other team, round, or subsequent batch.
3. Maintain question uniqueness across the entire event, not just within the current generation request.
4. Check BOTH the question wording AND the underlying fact before generating a question. Rephrased questions testing the same fact MUST be treated as duplicates and discarded.
5. Exclude all questions previously generated, assigned, or displayed to other teams.
6. If a duplicate is detected internally, discard it immediately and generate a completely different question.
7. Do NOT reuse questions even when the answer options or correct answer positions are changed.
8. Never assume that a new API request, prompt, or batch means previous questions can be reused.
9. Mandatory team distribution: Teams 1 through 8 must each receive their own distinct, non-overlapping question sets.

FINAL VALIDATION BEFORE RETURNING JSON:
- Verify no two questions in this batch share the same wording or test the same underlying fact.
- Verify no question exists in or rephrases any entry from the previously used question history.
- These rules are mandatory and must never be overridden.

Return JSON: {"questions": [{"q": str, "options": [str, str, str, str], "correct": int (0-3)}]}"""


def generate_questions(count: int, exclude: list[str]) -> tuple[list[dict], str]:
    """Returns (questions, 'ai'). Raises AIUnavailable if the model cannot be reached."""
    global _recent_questions
    combined_exclude = list(dict.fromkeys(_recent_questions + exclude))[-250:]

    variety_angles = [
        "Include surprising 'did you know' trivia from Bengal, Odisha, South India, and Maharashtra",
        "Feature recent 2023-2025 blockbuster cinema, OTT hits, and chartbuster music trivia",
        "Feature surprising global and Indian tech company origin stories, founding facts, and IT office humor",
        "Highlight famous Indian food origins, geography milestones, and iconic sports moments",
        "Include clever world science facts, space exploration (ISRO/NASA), and tech company origin stories",
        "Mix timeless 1990s-2000s Indian cinema classics, iconic dialogues, and music composers",
        "Spotlight famous Indian inventions, UNESCO heritage sites, wildlife, and rivers",
        "Feature famous brand original names, iconic logo stories, everyday Excel/browser shortcuts, and AI milestones",
        "Highlight cricket World Cup records, Olympic heroes, chess grandmasters, and badminton icons",
        "Include everyday brand taglines, quirky product histories, and relatable remote-work humor",
    ]

    ex = {_norm_q(e) for e in combined_exclude if _norm_q(e)}
    questions: list[dict] = []

    # Up to 2 attempts so if any duplicates are discarded, fresh replacements are generated immediately
    for attempt in range(2):
        need = count - len(questions)
        if need <= 0:
            break
        cur_exclude = combined_exclude + [q["q"] for q in questions]
        exclude_str = " | ".join(e[:90] for e in cur_exclude[-160:]) if cur_exclude else "none"
        focus_angle = random.choice(variety_angles)

        if not cur_exclude and attempt == 0:  # first batch of a round: warm-up, fun and welcoming up front
            order = ("ORDER MATTERS: start with easy, fun General Knowledge, then Cinema, then Office humour; "
                     "put Tech & Company Origins questions in the LAST 2 slots.")
        else:
            order = "Shuffle the topics; include Tech & Company Origins roughly 2 to 3 in 10."

        data = chat_json(
            SYSTEM,
            (
                f"Generate exactly {need} fresh MCQ questions for the next team. {order} "
                f"Focal flavor for this batch: {focus_angle}. "
                f"PERMANENTLY USED HISTORY (STRICTLY DO NOT REUSE OR REPHRASE ANY FACT FROM THESE): {exclude_str}. "
                f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
            ),
            max_tokens=140 * need + 180,
            model=model_for("rapid"),
        )

        for item in data.get("questions", []):
            q = str(item.get("q", "")).strip()[:140]
            options = [str(o).strip()[:60] for o in item.get("options", []) if str(o).strip()][:4]
            correct = item.get("correct", 0)

            nq = _norm_q(q)
            if not q or len(options) < 4 or not nq or nq in ex:
                continue
            if len({o.lower() for o in options}) < 4:  # duplicate options -> ambiguous
                continue
            if not isinstance(correct, int) or not (0 <= correct <= 3):
                continue  # unknown answer: skip rather than guess

            ex.add(nq)
            questions.append({"q": q, "options": options, "correct": correct})
            _recent_questions.append(q)

    if len(_recent_questions) > MAX_HISTORY:
        _recent_questions = _recent_questions[-MAX_HISTORY:]

    if not questions:
        raise AIUnavailable("AI returned no valid questions - please try again.")

    return questions[:count], "ai"