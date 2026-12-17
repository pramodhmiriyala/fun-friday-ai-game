import { Injectable, computed, signal } from '@angular/core';
import { PUZZLES } from '../core/games.data';
import { persisted, secureRandomInt } from '../core/store';
import { AiApiService, PersonCard, RapidQuestion } from './ai-api.service';
import { ConfettiService } from './confetti.service';
import { ScoringService } from './scoring.service';
import { SoundService } from './sound.service';
import { TeamService } from './team.service';
import { TimerService } from './timer.service';
import { HostAuthService } from './host-auth.service';

function shuffled(n: number): number[] {
  const a = Array.from({ length: n }, (_, i) => i);
  for (let i = n - 1; i > 0; i--) { const j = secureRandomInt(i + 1); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

interface ClassicState {
  rapid: {
    questions: RapidQuestion[];
    pos: number;
    phase: 'idle' | 'live' | 'done';
    correct: number;
    wrong: number;
    selected: number | null;
    usedQs: string[];
    fetchedAt?: number;
  };
  puzzle: { order: number[]; pos: number; phase: 'idle' | 'live' | 'revealed'; open: number[]; showHint: boolean; tick: number };
  person: {
    people: PersonCard[];
    pos: number;
    clues: number;
    revealed: boolean;
    usedNames: string[];
    verdict?: 'correct' | 'missed' | null;
    awardedPts?: number;
    winnerTeam?: string | null;
    fetchedAt?: number;
  };
}

const RAPID_SECONDS = 60;
const PUZZLE_STEP_SECONDS = 4;
const STALE_QUEUE_MS = 6 * 3600 * 1000; // 6 hours: auto-retire previous-day leftover queues into used history

@Injectable({ providedIn: 'root' })
export class ClassicGamesService {
  readonly state = persisted<ClassicState>('classic_v3', {
    rapid:  { questions: [], pos: 0, phase: 'idle', correct: 0, wrong: 0, selected: null, usedQs: [] },
    puzzle: { order: shuffled(PUZZLES.length), pos: 0, phase: 'idle', open: [], showHint: false, tick: 0 },
    person: { people: [], pos: 0, clues: 1, revealed: false, verdict: null, awardedPts: 0, winnerTeam: null, usedNames: [] },
  });

  readonly rapidLoading  = signal(false);
  readonly personLoading = signal(false);
  readonly rapidError    = signal<string | null>(null);
  readonly personError   = signal<string | null>(null);

  readonly rapidTimer;
  readonly puzzleTimer;
  private puzzleLoop?: ReturnType<typeof setInterval>;
  private rapidNextTimeout?: ReturnType<typeof setTimeout>;

  readonly rapidQ = computed(() => {
    const r = this.state().rapid;
    const q = r.questions[r.pos];
    return q && Array.isArray(q.options) && q.options.length === 4 ? q : null;
  });
  readonly puzzle      = computed(() => PUZZLES[this.state().puzzle.order[this.state().puzzle.pos % PUZZLES.length]]);
  readonly person      = computed(() => this.state().person.people[this.state().person.pos] ?? null);
  readonly puzzlePrize = computed(() => Math.max(2, 18 - this.state().puzzle.open.length * 2) - (this.state().puzzle.showHint ? 2 : 0));
  readonly personPrize = computed(() => Math.max(2, 12 - this.state().person.clues * 2));

  constructor(
    timers: TimerService,
    private sound: SoundService,
    private team: TeamService,
    private scoring: ScoringService,
    private confetti: ConfettiService,
    private api: AiApiService,
    private auth: HostAuthService,
  ) {
    this.rapidTimer  = timers.create('rapid', RAPID_SECONDS);
    this.puzzleTimer = timers.create('puzzle', 0);
    this.rapidTimer.onExpire(() => {
      if (this.state().rapid.phase === 'live') {
        clearTimeout(this.rapidNextTimeout);
        this.sound.buzzer();
        this.confetti.burst(0.5, 0.4, 80);
        // Permanently mark the currently displayed question as USED and advance pos so the next team never sees it
        const r = this.state().rapid;
        const cur = this.rapidQ();
        const usedQs = cur ? Array.from(new Set([...r.usedQs, cur.q])).slice(-250) : r.usedQs;
        const nextPos = cur ? r.pos + 1 : r.pos;
        this.patch('rapid', { phase: 'done', selected: null, usedQs, pos: nextPos });
      }
    });

    // Auto-retire leftover queued questions from previous days (>6h old) into permanent USED history
    // so a new event day ALWAYS starts with 100% fresh AI questions while remembering old ones to exclude!
    const now = Date.now();
    const curRapid = this.state().rapid;
    if (curRapid.questions.length > 0 && (!curRapid.fetchedAt || now - curRapid.fetchedAt > STALE_QUEUE_MS)) {
      const retiredQs = curRapid.questions.map((q) => q.q).filter(Boolean);
      this.patch('rapid', {
        questions: [],
        pos: 0,
        phase: 'idle',
        selected: null,
        usedQs: Array.from(new Set([...curRapid.usedQs, ...retiredQs])).slice(-250),
      });
    }
    const curPerson = this.state().person;
    if (curPerson.people.length > 0 && (!curPerson.fetchedAt || now - curPerson.fetchedAt > STALE_QUEUE_MS)) {
      const retiredNames = curPerson.people.map((p) => p.name).filter(Boolean);
      this.patch('person', {
        people: [],
        pos: 0,
        clues: 1,
        revealed: false,
        verdict: null,
        awardedPts: 0,
        winnerTeam: null,
        usedNames: Array.from(new Set([...curPerson.usedNames, ...retiredNames])).slice(-220),
      });
    }
  }

  private patch<K extends keyof ClassicState>(k: K, v: Partial<ClassicState[K]>) {
    this.state.update(s => ({ ...s, [k]: { ...s[k], ...v } }));
  }

  /* ── AI fetch helpers ───────────────────────────────────────────────────── */

  async fetchRapidQuestions(append = false) {
    if (this.rapidLoading()) return;
    this.rapidLoading.set(true);
    this.rapidError.set(null);
    try {
      const rs = this.state().rapid;
      // exclude questions still queued + recently played (up to 200) so 7-8 teams never see repeats
      const upcoming = rs.questions.slice(rs.pos).map((q) => q.q);
      const excludeList = Array.from(new Set([...rs.usedQs.slice(-200), ...upcoming]));
      const r = await this.api.rapidQuestions(10, excludeList);
      const seen = new Set(excludeList.map((x) => x.trim().toLowerCase()));
      const fresh = r.questions.filter((q) => {
        const k = q.q.trim().toLowerCase();
        if (seen.has(k)) return false;
        seen.add(k);
        return true;
      });
      if (append) {
        const cur = this.state().rapid;
        this.patch('rapid', { questions: [...cur.questions.slice(cur.pos), ...(fresh.length ? fresh : r.questions)], pos: 0, fetchedAt: Date.now() });
      } else {
        this.patch('rapid', { questions: fresh.length ? fresh : r.questions, pos: 0, selected: null, fetchedAt: Date.now() });
      }
    } catch (e) { this.rapidError.set((e as Error).message); }
    finally {
      this.rapidLoading.set(false);
      // if the round was paused while waiting for questions, continue the clock
      if (this.state().rapid.phase === 'live' && this.rapidQ() && !this.rapidTimer.running() && this.rapidTimer.remainingMs() > 0) {
        this.rapidTimer.resume();
      }
    }
  }

  async fetchPersonCards() {
    if (this.personLoading()) return;
    this.personLoading.set(true);
    this.personError.set(null);
    try {
      const allCurrent = this.state().person.people.map(x => x.name).filter(Boolean);
      const combinedExclude = Array.from(new Set([...this.state().person.usedNames, ...allCurrent])).slice(-220);
      const r = await this.api.personCards(combinedExclude);
      const seen = new Set(combinedExclude.map(x => x.trim().toLowerCase()));
      const fresh = r.people.filter(p => {
        const k = p.name.trim().toLowerCase();
        if (seen.has(k)) return false;
        seen.add(k);
        return true;
      });
      this.patch('person', { people: fresh.length ? fresh : r.people, pos: 0, clues: 1, revealed: false, verdict: null, awardedPts: 0, winnerTeam: null, usedNames: combinedExclude, fetchedAt: Date.now() });
    } catch (e) { this.personError.set((e as Error).message); }
    finally { this.personLoading.set(false); }
  }

  /* ── Rapid Fire MCQs ────────────────────────────────────────────────────── */

  async rapidStart() {
    // Skip past any question already marked USED so every team starts on a guaranteed-fresh question
    const r0 = this.state().rapid;
    const usedSet = new Set(r0.usedQs.map((x) => x.trim().toLowerCase()));
    let nextPos = r0.pos;
    while (nextPos < r0.questions.length && usedSet.has(r0.questions[nextPos].q.trim().toLowerCase())) {
      nextPos++;
    }
    if (nextPos !== r0.pos) {
      this.patch('rapid', { pos: nextPos });
    }
    if (!this.rapidQ()) await this.fetchRapidQuestions();
    if (!this.rapidQ()) return;
    clearTimeout(this.rapidNextTimeout);
    this.sound.whoosh();
    this.patch('rapid', { phase: 'live', correct: 0, wrong: 0, selected: null });
    this.rapidTimer.start(RAPID_SECONDS);
    this.fetchRapidQuestions(true); // warm the next batch right away so questions never run out
  }

  rapidChoose(optionIndex: number) {
    const r = this.state().rapid;
    const q = this.rapidQ();
    if (r.phase !== 'live' || !q || r.selected !== null) return;

    const isRight = optionIndex === q.correct;
    const usedQs = Array.from(new Set([...r.usedQs, q.q])).slice(-250);

    if (isRight) {
      this.scoring.award(this.team.activeTeamId(), 5, 'rapid', q.q);
      this.sound.correct();
      this.patch('rapid', { selected: optionIndex, correct: r.correct + 1, usedQs });
    } else {
      this.sound.wrong();
      this.patch('rapid', { selected: optionIndex, wrong: r.wrong + 1, usedQs });
    }

    clearTimeout(this.rapidNextTimeout);
    this.rapidNextTimeout = setTimeout(() => {
      if (this.state().rapid.phase === 'live') {
        this.rapidNext();
      }
    }, isRight ? 650 : 1050);
  }

  rapidNext() {
    clearTimeout(this.rapidNextTimeout);
    const cur = this.rapidQ();
    if (cur && !this.state().rapid.usedQs.includes(cur.q)) {
      this.patch('rapid', { usedQs: Array.from(new Set([...this.state().rapid.usedQs, cur.q])).slice(-250) }); // passed questions count as played too
    }
    const nextPos = this.state().rapid.pos + 1;
    this.patch('rapid', { pos: nextPos, selected: null });
    const remaining = this.state().rapid.questions.length - nextPos;
    if (remaining <= 5) this.fetchRapidQuestions(true); // prefetch early (AI takes ~10-15s)
    if (remaining <= 0 && this.state().rapid.phase === 'live') this.rapidTimer.pause(); // fair: clock waits for the AI
  }

  rapidStop() {
    clearTimeout(this.rapidNextTimeout);
    this.rapidTimer.reset(RAPID_SECONDS);
    const r = this.state().rapid;
    const cur = r.phase === 'live' ? this.rapidQ() : null;
    const usedQs = cur ? Array.from(new Set([...r.usedQs, cur.q])).slice(-250) : r.usedQs;
    const nextPos = cur ? r.pos + 1 : r.pos;
    this.patch('rapid', { phase: 'idle', selected: null, usedQs, pos: nextPos });
  }

  /* ── Picture Puzzle ─────────────────────────────────────────────────────── */
  puzzleStart() {
    this.sound.whoosh();
    this.patch('puzzle', { phase: 'live', open: [], showHint: false });
    clearInterval(this.puzzleLoop);
    this.puzzleLoop = setInterval(() => {
      const p = this.state().puzzle;
      if (p.phase !== 'live' || p.open.length >= 8) { clearInterval(this.puzzleLoop); return; }
      this.puzzleOpenTile();
    }, PUZZLE_STEP_SECONDS * 1000);
    this.puzzleOpenTile();
  }
  puzzleOpenTile() {
    const p = this.state().puzzle;
    const closed = Array.from({ length: 9 }, (_, i) => i).filter(i => !p.open.includes(i));
    if (closed.length <= 1) return;
    this.sound.tick();
    this.patch('puzzle', { open: [...p.open, closed[secureRandomInt(closed.length)]] });
  }
  puzzleHint() { this.patch('puzzle', { showHint: true }); }
  puzzleSolve(teamId: string | null = this.team.activeTeamId()) {
    if (this.state().puzzle.phase !== 'live') return;
    clearInterval(this.puzzleLoop);
    this.scoring.award(teamId, this.puzzlePrize(), 'puzzle', this.puzzle().answer);
    this.sound.correct();
    this.confetti.burst(0.5, 0.5, 120);
    this.patch('puzzle', { phase: 'revealed' });
  }
  /** Only the logged-in host can reveal the answer. */
  puzzleReveal() {
    this.auth.gate(() => { clearInterval(this.puzzleLoop); this.sound.reveal(); this.patch('puzzle', { phase: 'revealed' }); });
  }
  puzzleNext() { clearInterval(this.puzzleLoop); this.patch('puzzle', { pos: this.state().puzzle.pos + 1, phase: 'idle', open: [], showHint: false }); }

  private nextTeamCards: PersonCard[] = [];

  /* ── Guess the Person ───────────────────────────────────────────────────── */
  personClue() {
    const p = this.state().person;
    if (p.clues < 5 && !p.revealed) { this.sound.click(); this.patch('person', { clues: p.clues + 1 }); }
  }
  personSolve(teamId: string | null = this.team.activeTeamId()) {
    if (this.state().person.revealed) return;
    const name = this.person()?.name ?? '';
    const prize = this.personPrize();
    const teamName = this.team.activeTeam()?.name ?? 'Team';
    this.scoring.award(teamId, prize, 'person', name);
    this.sound.correct();
    this.confetti.burst(0.5, 0.5, 120);
    this.patch('person', {
      revealed: true,
      verdict: 'correct',
      awardedPts: prize,
      winnerTeam: teamName,
      usedNames: name ? Array.from(new Set([...this.state().person.usedNames, name])).slice(-220) : this.state().person.usedNames,
    });
  }
  /** Reveal without awarding points. */
  personReveal() {
    this.auth.gate(() => {
      this.sound.reveal();
      const name = this.person()?.name ?? '';
      this.patch('person', {
        revealed: true,
        verdict: 'missed',
        awardedPts: 0,
        winnerTeam: null,
        usedNames: name ? Array.from(new Set([...this.state().person.usedNames, name])).slice(-220) : this.state().person.usedNames,
      });
    });
  }
  personNext() {
    const p = this.state().person;
    const nextPos = p.pos + 1;
    const allCurrent = p.people.map(x => x.name).filter(Boolean);
    const updatedUsed = Array.from(new Set([...p.usedNames, ...allCurrent])).slice(-220);

    // Pre-fetch next team's riddles while current team is on Question 4 or 5:
    if (nextPos >= 3 && this.nextTeamCards.length === 0) {
      this.api.personCards(updatedUsed).then(res => {
        const seen = new Set(updatedUsed.map(x => x.trim().toLowerCase()));
        this.nextTeamCards = res.people.filter(card => !seen.has(card.name.trim().toLowerCase()));
      }).catch(() => {});
    }

    if (nextPos >= p.people.length) {
      // 5 questions completed for this team! Swap to pre-fetched cards instantly (0s wait)
      if (this.nextTeamCards.length >= 3) {
        const fresh = this.nextTeamCards;
        this.nextTeamCards = [];
        this.patch('person', { people: fresh, pos: 0, clues: 1, revealed: false, verdict: null, awardedPts: 0, winnerTeam: null, usedNames: updatedUsed, fetchedAt: Date.now() });
      } else {
        this.nextTeamCards = [];
        this.patch('person', { usedNames: updatedUsed, verdict: null, awardedPts: 0, winnerTeam: null });
        this.fetchPersonCards();
      }
    } else {
      this.patch('person', { pos: nextPos, clues: 1, revealed: false, verdict: null, awardedPts: 0, winnerTeam: null, usedNames: updatedUsed });
    }
  }
}
