import { Injectable, computed, effect, inject, signal } from '@angular/core';
import { AiApiService } from './ai-api.service';
import { HostAuthService } from './host-auth.service';
import { ScoringService } from './scoring.service';
import { SoundService } from './sound.service';
import { TeamService } from './team.service';

export interface SyncedGameState {
  teams: any[];
  active_team_id: string | null;
  scores: any[];
  last_award: any;
  updated_at: number;
}

@Injectable({ providedIn: 'root' })
export class HostSyncService {
  private api = inject(AiApiService);
  private auth = inject(HostAuthService);
  private team = inject(TeamService);
  private scoring = inject(ScoringService);
  private sound = inject(SoundService);

  readonly modalOpen = signal(false);
  readonly busy = signal(false);
  readonly error = signal<string | null>(null);
  readonly toastMsg = signal<string | null>(null);
  readonly cloudState = signal<SyncedGameState | null>(null);

  private autoPushTimer: any = null;
  private toastTimer: any = null;

  constructor() {
    // Auto-backup to cloud in the background whenever Host 1 has teams/scores and is logged in:
    effect(() => {
      const teams = this.team.teams();
      const scores = this.scoring.entries();
      const token = this.auth.token();

      if (token && teams.length > 0) {
        clearTimeout(this.autoPushTimer);
        this.autoPushTimer = setTimeout(() => {
          this.pushSilently();
        }, 2000);
      }
    });
  }

  showToast(msg: string) {
    this.toastMsg.set(msg);
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => {
      this.toastMsg.set(null);
    }, 4500);
  }

  openSyncModal() {
    this.auth.gate(() => {
      this.error.set(null);
      this.modalOpen.set(true);
      this.fetchCloudState();
    });
  }

  closeSyncModal() {
    this.modalOpen.set(false);
  }

  async fetchCloudState() {
    try {
      this.busy.set(true);
      const res = await this.api.hostLoadSync(this.auth.token());
      this.cloudState.set(res);
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }

  private async pushSilently() {
    try {
      const payload = {
        teams: this.team.teams(),
        active_team_id: this.team.activeTeamId(),
        scores: this.scoring.entries(),
        last_award: this.scoring.lastAward(),
      };
      await this.api.hostSaveSync(payload, this.auth.token());
    } catch {
      /* silent background backup */
    }
  }

  async pushToCloud() {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set(null);
    try {
      const payload = {
        teams: this.team.teams(),
        active_team_id: this.team.activeTeamId(),
        scores: this.scoring.entries(),
        last_award: this.scoring.lastAward(),
      };
      const res = await this.api.hostSaveSync(payload, this.auth.token());
      this.cloudState.set(res.state);
      this.sound.click();
      this.showToast(`☁️ Saved ${payload.teams.length} teams & ${payload.scores.length} score events to cloud!`);
      this.closeSyncModal();
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }

  async pullFromCloud() {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set(null);
    try {
      const state = await this.api.hostLoadSync(this.auth.token());
      this.cloudState.set(state);

      if (!state.teams || state.teams.length === 0) {
        this.error.set('No teams found in cloud backup yet. Ask Host 1 to click "Save to Cloud" first.');
        return;
      }

      this.team.teams.set(state.teams);
      if (state.active_team_id) {
        this.team.activeTeamId.set(state.active_team_id);
      }
      if (state.scores) {
        this.scoring.entries.set(state.scores);
      }
      if (state.last_award) {
        this.scoring.lastAward.set(state.last_award);
      }

      const totalPts = (state.scores || []).reduce((sum: number, s: any) => sum + (s.points || 0), 0);
      this.sound.correct();
      this.showToast(`🎉 Synced with Host 1! Loaded ${state.teams.length} teams & ${totalPts} total points.`);
      this.closeSyncModal();
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }
}
