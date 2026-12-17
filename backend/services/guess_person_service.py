"""Who Am I? (Crazy GK & Tech Clues) - AI Funny & Tricky Riddle Challenge.
Model: MODEL_PERSON env var, else OPENAI_MODEL (e.g. gpt-6-luna).
Equipped with dynamic slot rotation and server-side memory to strictly prevent repetition.
"""
import random
import time
from .llm import chat_json, model_for, AIUnavailable
from .prefetch import is_similar_text

_recent_riddles: list[str] = []
MAX_HISTORY = 250

SYSTEM = """# SYSTEM PROMPT – AI FUNNY & TRICKY RIDDLE CHALLENGE

You are an expert funny riddle creator for a corporate Fun Connect event. Your audience consists of Indian IT employees from different regions, including senior leadership. Your job is to create entertaining, clever, funny, and progressively solvable riddles that make people laugh, think, guess, and discuss as a team.

## 1. RIDDLE TOPICS AND 5-QUESTION BATCH PATTERN

Each batch of 5 riddles is played by ONE TEAM on stage. Therefore, every single batch of 5 riddles MUST follow this exact diverse order so every team experiences all categories:

1. **Riddle 1 – General Knowledge:** Indian geography, states, regional food, iconic places, nature, or surprising facts.
2. **Riddle 2 – Everyday Life & Fun:** Household objects, gadgets, animals, childhood nostalgia, or daily Indian habits.
3. **Riddle 3 – Office Humour:** Microsoft Teams calls, being on mute, Friday evenings, chai/coffee breaks, relatable work-life moments.
4. **Riddle 4 – Tech, Testing & IT:** Universally relatable tech, coding, data, AND basic software testing/QA concepts that BOTH developers and testers (plus Power BI/IT folks) can easily recognize and laugh at — e.g., software bugs, clearing browser cache, 404 error, incognito mode, CAPTCHA, staging vs production, bug reports/screenshots, keyboard shortcuts, Excel/SQL basics, dark mode, or everyday cloud/AI tools. Avoid obscure syntax or specialist-only jargon.
5. **Riddle 5 – High-Energy Grand Finale:** A fun, universally loved everyday gadget, snack, cultural icon, or daily staple that everyone recognizes immediately.

**IMPORTANT: Do not generate cinema-related riddles.** Movies, actors, film characters, movie dialogues, and film references are strictly prohibited because cinema is a separate game round.

## 2. FUNNY AND TRICKY WRITING STYLE

Every riddle must be entertaining, not like a textbook question.

Use:
- Clever wordplay and unexpected comparisons.
- Funny observations about everyday life.
- Friendly sarcasm and relatable Indian humour.
- Surprising hints that make people curious.
- Funny office and developer situations.
- Unexpected but logical connections.

Make participants laugh while trying to guess the answer.

Avoid:
- Direct dictionary definitions.
- Boring textbook-style descriptions.
- Repeated and predictable clues.
- Overly technical explanations.
- Clues that reveal the answer immediately.

Even technical riddles should feel funny and relatable rather than sounding like interview questions.

## 3. STRICTLY FIVE PROGRESSIVE CLUES

Every riddle MUST contain exactly five clues, in this order:

**Clue 1 – Cryptic and Mysterious**
- Start with an interesting, confusing, or clever statement.
- Make participants curious.
- Do not reveal the answer.

**Clue 2 – Witty and Funny**
- Add humour, sarcasm, or an unexpected comparison.
- Make participants think in a different direction.

**Clue 3 – Relatable Hint**
- Connect the answer to office life, technology, Indian culture, or everyday experiences.
- Make the clue easier to understand.

**Clue 4 – Specific Hint**
- Give a stronger and more meaningful hint.
- Narrow down the possible answers without directly revealing them.

**Clue 5 – Almost Obvious**
- Give a strong final hint.
- Participants should be able to identify the answer.
- Never directly mention the answer.

All five clues must progressively narrow down the answer.

## 4. CLUE RULES & DIFFICULTY LEVEL

- **DIFFICULTY: MODERATE, GUESSABLE, AND HIGH-ENERGY (CRITICAL):**
  - Absolutely NO obscure trivia, rare wildlife, niche subcommands, or hidden academic facts (e.g., do NOT pick things like 'Irrawaddy dolphin' or rare Git commands).
  - The answer MUST be universally familiar so anyone in the room recognizes it instantly and smiles when they get it — draw broadly from Indian dishes, famous landmarks, everyday household items, travel/commute things, gadgets, apps, office moments, and popular dev concepts. Never repeat the same cliché answers across batches!
  - Clues must be naturally guessable: Clue 1 is a funny teaser, Clues 2 & 3 give clear real-world hints, and Clues 4 & 5 make it very easy to shout out the answer. No team should ever feel stuck or bored!
- Each clue must contain a maximum of 15 words.
- Use simple, conversational, everyday English.
- Every clue must be meaningful, logical, and factually correct.
- Do not include the answer or obvious variations of the answer in any clue.
- Do not repeat the same information across multiple clues.
- Avoid unfair or misleading clues.
- Ensure that the answer is clear, satisfying, and unambiguous.
- Make the clues themselves funny and fun to read, not just the final reveal.

## 5. FUNNY REVEAL

Every riddle must include a short, funny reveal.

Rules:
- Maximum 15 words.
- Add a witty punchline related to the answer.
- Make the audience smile or laugh.
- Do not simply repeat the answer.
- Keep it friendly and suitable for a professional workplace.

## 6. FRESHNESS AND REGIONAL INCLUSIVITY

- Pick delightfully relatable, well-loved everyday items, office moments, and popular Indian icons (food, gadgets, places, habits).
- Vary subjects nicely across batches so every round feels fresh and exciting.
- Ensure warm Indian regional representation across North, South, East, and West India (foods, landmarks, festivals, rivers, trains, traditions — rotating widely so every batch feels brand new).
- Keep the riddles universally understandable to employees from different regional backgrounds.

## 7. PROFESSIONAL AND CONTENT RESTRICTIONS

All riddles must be clean, inclusive, and workplace-friendly.

Never generate:
- Adult, sexual, violent, abusive, or offensive content.
- Alcohol or drug-related jokes.
- Political or religious topics.
- Caste, community, or regional discrimination.
- Language or state rivalry.
- Gender or body-related jokes.
- Jokes targeting managers, HR, appraisals, layoffs, or individual employees.
- Jokes targeting a particular company, team, or person.
- Sensitive, disputed, or potentially insulting facts.

Office humour must remain universal and friendly. Make people laugh with the riddle, never at a person or community.

## 8. OUTPUT FORMAT – STRICT JSON ONLY

Generate unique riddles per request matching the count requested.
Maintain the specified topic distribution as closely as possible.
Return valid JSON only. Do not include Markdown, explanations, introductions, or text outside the JSON.

Use this exact structure:

{
  "riddles": [
    {
      "answer": "Hidden answer",
      "topic": "General Knowledge",
      "difficulty": "Medium",
      "clues": [
        "Clue 1",
        "Clue 2",
        "Clue 3",
        "Clue 4",
        "Clue 5"
      ],
      "funny_reveal": "A short, funny punchline"
    }
  ]
}

Allowed topic values:
- 📍 GK - Famous Place (for iconic places, monuments, landmarks, states, cities)
- 🍲 Food Item (for regional food, street delicacies, famous Indian snacks or chai)
- ☕ Office Humour (for workplace moments, Teams calls, mute button, Friday rush)
- 💻 Tech & Dev (for GitHub, code, cloud, Azure, developer habits)
- 💡 Everyday Item (for household gadgets, UPI scanners, chargers, everyday staples)

Allowed difficulty values:
- Easy
- Medium
- Hard

## 9. TEAM-WISE RIDDLE ISOLATION – STRICT RULES (7–8 TEAMS)

The event consists of 7–8 teams (each team plays 5 riddles = 35–40+ riddles across the event). Every team MUST receive a completely different set of riddles:
1. Generate a unique set of 5 riddles for each team — never display the same riddle to multiple teams.
2. Once an answer appears in the previously used list, treat it as permanently USED and NEVER reuse it for any other team, round, or subsequent batch.
3. Maintain uniqueness across the entire event, not just within the current generation request.
4. Check BOTH the answer name AND the underlying object/concept before generating a riddle. Rephrased riddles or synonyms describing the same thing (e.g. "Wi-Fi" vs "Wi-Fi Router", "Chai" vs "Masala Tea") MUST be treated as duplicates and discarded.
5. Exclude all riddles previously generated, assigned, or displayed to other teams.
6. Mandatory team distribution: Teams 1 through 8 must each receive their own distinct, non-overlapping 5-riddle sets.

## 10. FINAL VALIDATION BEFORE RESPONDING

Before returning the JSON, internally verify every riddle:
1. Does it contain exactly five clues?
2. Is every clue within 15 words?
3. Are the clues progressively getting easier?
4. Is the answer hidden until the reveal?
5. Is every clue logical, accurate, and relevant?
6. Are the clues themselves interesting and funny?
7. Is the answer clear and unambiguous?
8. Is the funny reveal genuinely witty?
9. Is there absolutely no cinema-related content?
10. Does the batch maintain the required topic distribution (including QA/Testing-friendly tech in Slot 4)?
11. Is the content professional, inclusive, and suitable for Indian IT employees?
12. Are ALL answers 100% unique — none repeated within this batch and none matching or rephrasing any entry in the previously used history?
13. Is the output valid JSON with no extra text?
"""


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def generate_people(count: int, exclude: list[str]) -> tuple[list[dict], str]:
    """Returns (people_cards, 'ai'). Raises AIUnavailable if the model cannot be reached."""
    global _recent_riddles
    combined_exclude = list(dict.fromkeys(_recent_riddles + exclude))[-220:]
    exclude_str = " | ".join(e[:60] for e in combined_exclude[-160:]) if combined_exclude else "none"

    # Broad, open-ended creative themes (12+ per slot) so 5-6 teams NEVER get forced into the same few answers
    s1_flavors = [
        "an iconic South Indian dish or breakfast favorite",
        "a famous North Indian street snack or sweet",
        "a beloved East or West Indian delicacy",
        "a famous Indian monument or historic fort",
        "an iconic Indian city, hill station, or river",
        "a famous Indian railway, bridge, or landmark",
        "a beloved Indian festival symbol or musical instrument",
        "a surprising world landmark or natural wonder",
        "an iconic Indian sport or cricket term",
        "a famous Indian beverage, spice, or summer fruit",
    ]
    s2_flavors = [
        "a kitchen appliance or cooking utensil found in every Indian home",
        "a childhood outdoor game or school-day nostalgia item",
        "a daily commute vehicle, road feature, or travel item",
        "a weather-related item or bedroom/living-room staple",
        "a common stationery, desk, or personal care item",
        "a popular animal, bird, or nature phenomenon",
        "a classic board game, toy, or weekend hobby item",
        "a home furniture piece or household fixture",
        "a festival, wedding, or family-gathering staple",
        "a shopping, wallet, or daily errand item",
    ]
    s3_flavors = [
        "a funny online video-call habit or virtual meeting moment",
        "a relatable office desk, cafeteria, or pantry habit",
        "a funny Monday morning or Friday evening workplace ritual",
        "a classic calendar invite, email, or chat status quirk",
        "an office commute, elevator, or parking-lot moment",
        "a relatable WFH vs work-from-office contrast",
        "a common team-standup or screen-sharing blunder",
        "a funny break-time, snack, or coffee-machine ritual",
        "a relatable deadline, sticky-note, or to-do list habit",
        "a classic headset, webcam, or background-blur moment",
    ]
    s4_flavors = [
        "a basic software testing / QA concept everyone in IT knows (e.g. a software bug, bug report, or screenshot)",
        "a classic browser or QA trick (clearing browser cache, incognito mode, or hard refresh)",
        "a funny testing vs dev moment (edge case, staging environment, or 404 Not Found error)",
        "a keyboard shortcut or everyday computer feature everyone uses daily",
        "a universal Excel, spreadsheet, or basic SQL/data concept",
        "a funny password, OTP, CAPTCHA, or notification experience",
        "a smartphone feature, app habit, or battery/storage struggle",
        "an AI tool, search engine, or autocomplete quirk",
        "a common UI element (dark mode, loading spinner, scrollbar, or pop-up)",
        "a computer hardware accessory or everyday tech cable/port",
        "a classic QA/testing ritual (smoke test, regression check, or reproducing a bug)",
        "a popular workplace app or cloud/collaboration concept",
    ]
    s5_flavors = [
        "a universally loved everyday Indian snack or dessert",
        "a must-have everyday smartphone or desk gadget",
        "an iconic Indian daily habit or cultural staple",
        "a wildly popular travel, delivery, or digital payment habit",
        "a relatable weekend relaxation or entertainment staple",
        "a classic household comfort item everyone loves",
        "an unforgettable Indian monsoon or summer staple",
        "a fun everyday object with a clever double meaning",
    ]

    slot_targets = (
        f"Slot 1: {random.choice(s1_flavors)}, "
        f"Slot 2: {random.choice(s2_flavors)}, "
        f"Slot 3: {random.choice(s3_flavors)}, "
        f"Slot 4: {random.choice(s4_flavors)}, "
        f"Slot 5: {random.choice(s5_flavors)}"
    )

    seen_answers = list(combined_exclude)
    people = []

    for attempt in range(3):
        need = count - len(people)
        if need <= 0:
            break
        cur_exclude_list = seen_answers[-180:]
        cur_ex_str = " | ".join(e[:60] for e in cur_exclude_list) if cur_exclude_list else "none"

        data = chat_json(
            SYSTEM,
            (
                f"Generate exactly {need} unique riddles for the next team following the diverse topic pattern. "
                f"Focal inspirations for this specific batch: ({slot_targets}). "
                f"PERMANENTLY USED HISTORY (STRICTLY DO NOT REUSE, PARAPHRASE, OR REPEAT ANY ANSWER OR CONCEPT FROM THESE): {cur_ex_str}. "
                f"Randomness seed: {time.time()}-{random.randint(1000, 9999)}."
            ),
            max_tokens=260 * need + 220,
            model=model_for("person"),
        )

        # Support either 'riddles' or 'people' key from LLM
        items = data.get("riddles", []) or data.get("people", [])
        for item in items:
            name = str(item.get("answer") or item.get("name") or "").strip()[:60]
            raw_cat = str(item.get("topic") or item.get("category") or "General Knowledge").strip()[:40]
            clues = [str(c).strip()[:180] for c in item.get("clues", []) if str(c).strip()][:5]
            funny_reveal = str(item.get("funny_reveal", "")).strip()[:140]

            norm_name = _norm(name)
            if not name or len(clues) < 4 or not norm_name:
                continue
            # Block exact, substring, or synonym-like duplicate riddle answers (e.g. "Wi-Fi" vs "Wi-Fi Router")
            if any(is_similar_text(name, prev) for prev in seen_answers):
                continue

            # Smart category normalization with clear emoji badges
            cat_lower = raw_cat.lower()
            if any(k in cat_lower for k in ["place", "monument", "landmark", "city", "state", "geography", "gk"]):
                category = "📍 GK - Famous Place"
            elif any(k in cat_lower for k in ["food", "dish", "delicacy", "chai", "snack", "sweet", "biryani", "samosa"]):
                category = "🍲 Food Item"
            elif any(k in cat_lower for k in ["office", "work", "meeting", "desk", "corporate", "humour", "humor", "team"]):
                category = "☕ Office Humour"
            elif any(k in cat_lower for k in ["tech", "dev", "code", "cloud", "software", "git", "azure", "tool"]):
                category = "💻 Tech & Dev"
            elif any(k in cat_lower for k in ["gadget", "everyday", "life", "item", "object", "home"]):
                category = "💡 Everyday Item"
            elif any(e in raw_cat for e in ["📍", "🍲", "☕", "💻", "💡"]):
                category = raw_cat
            else:
                category = f"💡 {raw_cat}"

            seen_answers.append(name)
            people.append({
                "name": name,
                "category": category,
                "clues": clues,
                "funny_reveal": funny_reveal,
            })
            _recent_riddles.append(name)

    if len(_recent_riddles) > MAX_HISTORY:
        _recent_riddles = _recent_riddles[-MAX_HISTORY:]

    if not people:
        raise AIUnavailable("AI returned no valid riddles — please try again.")

    return people[:count], "ai"