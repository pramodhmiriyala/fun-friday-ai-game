"""AI Rapid Fire - MCQ Questions service.
Questions are generated live by the AI (nothing hardcoded). Model: MODEL_RAPID env var, else OPENAI_MODEL.
Equipped with dynamic variety injection and server-side memory to strictly prevent repetition.
"""
import random
import time
from .llm import chat_json, model_for, AIUnavailable
from .prefetch import is_similar_text

_recent_questions: list[str] = []
_recent_answers: list[str] = []
MAX_HISTORY = 300


def _norm_q(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())

SYSTEM = """You write MCQ questions for 'Rapid Fire', a 60-second round of a company Fun Connect event.
Audience: Indian IT employees from ALL regions (Bengaluru, Chennai, Hyderabad/Telangana, Pune, Maharashtra, Kerala, Karnataka, North India, West Bengal, Odisha and the rest of East India), including senior leaders and top management present in the room.

MANDATORY 4-CATEGORY MIX IN EVERY SINGLE 10-QUESTION BATCH (STRICT — DO NOT SKIP ANY CATEGORY):
Every batch of 10 questions MUST contain ALL 4 categories in this EXACT count (scale proportionally if fewer than 10 are requested):
1. **Cinema (EXACTLY 3 questions — Pan-India Preference):**
   - Prioritize **Pan-Indian & universally famous blockbusters** that employees from ALL parts of India immediately recognize within 5 seconds (massive South Indian pan-India hits from Telugu/Tamil/Kannada/Malayalam, iconic Hindi classics, and global Hollywood blockbusters — plus universally famous Indian music composers/singers/songs).
   - Avoid obscure regional-only films that only one state would know in a 5-second speed quiz.
   - **STRICT RULE: NEVER put more than 1 Hindi movie question in a single batch!** Always mix across **3 different origins** (e.g., 1 South Indian Pan-India hit + 1 Hindi/Indian classic or music icon + 1 Hollywood blockbuster).
2. **General Knowledge & Sports (EXACTLY 3 questions):**
   - India geography and states, food by region, cricket and sports milestones, science, history, surprising "wow, really?" facts.
3. **Tech & Company Origins (EXACTLY 2 questions — inclusive for ALL IT roles: Dev, QA/Testing, Power BI/Data, and leadership):**
   - Skip deep developer-only coding trivia (no C#/.NET syntax, no obscure Azure/VS Code internals, no Jira or Docker).
   - Focus on surprising global/Indian company origin stories (what famous companies started out selling, original names, logo/brand histories & taglines) AND everyday "IT for Everyone" (popular AI tools, tech inventions, browser/Windows/Excel shortcuts, basic SQL/data terms).
4. **Office Humour (EXACTLY 2 questions):**
   - Light, relatable work-life questions (meetings, 'you're on mute', Friday evenings, chai/coffee breaks, WFH) where the correct answer is clearly the funny-but-obvious one.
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
- Verify ALL 4 categories are present in the exact required counts (for 10 Qs: 3 Cinema from 3 DIFFERENT languages [max 1 Hindi], 3 GK/Sports, 2 Tech & Company Origins, 2 Office Humour).
- Verify no two questions in this batch share the same wording or test the same underlying fact.
- Verify no question exists in or rephrases any entry from the previously used question history.
- These rules are mandatory and must never be overridden.

Return JSON: {"questions": [{"category": "Cinema" | "GK" | "Tech & Origins" | "Office Humour", "q": str, "options": [str, str, str, str], "correct": int (0-3)}]}"""


def generate_questions(count: int, exclude: list[str]) -> tuple[list[dict], str]:
    """Returns (questions, 'ai'). Raises AIUnavailable if the model cannot be reached."""
    global _recent_questions, _recent_answers
    combined_exclude = list(dict.fromkeys(_recent_questions + exclude))[-250:]

    # Pan-India preference trios: universally famous across ALL Indian regions, max 1 Hindi per batch!
    cinema_trios = [
        "1 Telugu Pan-India blockbuster + 1 Hindi iconic classic + 1 Hollywood blockbuster",
        "1 Tamil Pan-India blockbuster + 1 Kannada/Malayalam Pan-India hit + 1 Hollywood blockbuster",
        "1 Kannada Pan-India blockbuster + 1 Hindi/Indian iconic song/composer + 1 Telugu Pan-India hit",
        "1 Malayalam Pan-India hit + 1 Tamil iconic hit + 1 Hollywood blockbuster",
        "1 Telugu Pan-India blockbuster + 1 Pan-India music/singer/composer + 1 Hollywood blockbuster",
        "1 Tamil Pan-India hit + 1 Hindi all-time blockbuster + 1 Kannada/Malayalam Pan-India hit",
    ]
    gk_origin_angles = [
        "Bengal/Odisha/South India food & geography + global tech company original names",
        "ISRO/science & cricket records + Indian IT/startup founding stories",
        "UNESCO Indian landmarks & wildlife + famous logo/brand histories & Excel/browser shortcuts",
        "Olympic/chess/badminton milestones + surprising 'which is real?' facts & AI milestones",
    ]

    seen_qs = list(combined_exclude)
    seen_answers = {_norm_q(a) for a in _recent_answers if _norm_q(a)}
    questions: list[dict] = []

    # Up to 3 attempts so if any exact/rephrased/same-answer duplicates are discarded, fresh replacements are generated
    for attempt in range(3):
        need = count - len(questions)
        if need <= 0:
            break
        cur_exclude = seen_qs[-180:]
        exclude_str = " | ".join(e[:90] for e in cur_exclude) if cur_exclude else "none"
        ans_exclude_str = ", ".join(_recent_answers[-100:]) if _recent_answers else "none"
        cinema_trio = random.choice(cinema_trios)
        gk_angle = random.choice(gk_origin_angles)

        if need == 10:
            mix_instruction = (
                f"STRICT 4-CATEGORY QUOTA FOR THESE 10 QUESTIONS: "
                f"3 Cinema ({cinema_trio} — MAX 1 Hindi!), "
                f"3 GK & Sports, 2 Tech & Company Origins, 2 Office Humour. "
                f"Interleave/shuffle all 4 categories so no two consecutive questions are the same category."
            )
        else:
            mix_instruction = (
                f"Spread evenly across all 4 categories (Cinema [{cinema_trio}], GK & Sports, Tech & Company Origins, Office Humour)."
            )

        data = chat_json(
            SYSTEM,
            (
                f"Generate exactly {need} fresh MCQ questions for the next team. {mix_instruction} "
                f"GK & Origins flavor: {gk_angle}. "
                f"PERMANENTLY USED QUESTIONS (DO NOT REUSE OR REPHRASE): {exclude_str}. "
                f"ALREADY-USED ANSWERS/FACTS (DO NOT TEST THESE AGAIN): {ans_exclude_str}. "
                f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
            ),
            max_tokens=150 * need + 200,
            model=model_for("rapid"),
        )

        for item in data.get("questions", []):
            q = str(item.get("q", "")).strip()[:140]
            options = [str(o).strip()[:60] for o in item.get("options", []) if str(o).strip()][:4]
            correct = item.get("correct", 0)

            nq = _norm_q(q)
            if not q or len(options) < 4 or not nq:
                continue
            if len({o.lower() for o in options}) < 4:  # duplicate options -> ambiguous
                continue
            if not isinstance(correct, int) or not (0 <= correct <= 3):
                continue  # unknown answer: skip rather than guess

            # Block exact OR rephrased/keyword-overlapping duplicate questions
            if any(is_similar_text(q, prev) for prev in seen_qs):
                continue
            # Block duplicate underlying facts (same correct answer already tested in this event)
            ans_text = options[correct]
            n_ans = _norm_q(ans_text)
            if len(n_ans) >= 4 and n_ans in seen_answers:
                continue

            seen_qs.append(q)
            if len(n_ans) >= 4:
                seen_answers.add(n_ans)
                _recent_answers.append(ans_text)
            questions.append({"q": q, "options": options, "correct": correct})
            _recent_questions.append(q)

    if len(_recent_questions) > MAX_HISTORY:
        _recent_questions = _recent_questions[-MAX_HISTORY:]
    if len(_recent_answers) > MAX_HISTORY:
        _recent_answers = _recent_answers[-MAX_HISTORY:]

    if not questions:
        raise AIUnavailable("AI returned no valid questions - please try again.")

    return questions[:count], "ai"