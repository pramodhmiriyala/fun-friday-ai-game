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
  private pollTimer: any = null;
  private lastLocalUpdate = 0;
  private isApplyingRemote = false;

  constructor() {
    // 1. When Host logs in, automatically sync with cloud session:
    effect(() => {
      const isHost = this.auth.isHost();
      if (isHost) {
        this.handleHostLoginSync();
        this.startPolling();
      } else {
        this.stopPolling();
      }
    });

    // 2. Auto-backup to cloud whenever local teams or scores change while logged in:
    effect(() => {
      const teams = this.team.teams();
      const scores = this.scoring.entries();
      const activeId = this.team.activeTeamId();
      const isHost = this.auth.isHost();

      if (isHost && !this.isApplyingRemote && teams.length > 0) {
        this.lastLocalUpdate = Math.floor(Date.now() / 1000);
        clearTimeout(this.autoPushTimer);
        this.autoPushTimer = setTimeout(() => {
          this.pushSilently();
        }, 1500);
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

  /** Called automatically whenever Host logs in (Host 1 or Host 2) */
  async handleHostLoginSync() {
    try {
      this.busy.set(true);
      const cloud = await this.api.hostLoadSync(this.auth.token());
      this.cloudState.set(cloud);

      const localTeams = this.team.teams();
      const localScores = this.scoring.entries();
      const hasLocalData = localTeams.length > 0;
      const hasCloudData = cloud && cloud.teams && cloud.teams.length > 0;

      if (hasCloudData && !hasLocalData) {
        // Host 2 logged in on a new laptop: automatically pull Host 1's teams & scores!
        this.applyCloudState(cloud);
        const cloudPts = (cloud.scores || []).reduce((sum: number, s: any) => sum + (s.points || 0), 0);
        this.showToast(`🎉 Host session connected! Loaded ${cloud.teams.length} teams & ${cloudPts} pts.`);
      } else if (hasLocalData && !hasCloudData) {
        // Host 1 created teams before logging in: automatically push to cloud!
        await this.pushSilently();
        this.showToast(`☁️ Host session connected! Teams & scores backed up to cloud.`);
      } else if (hasCloudData && hasLocalData) {
        // Both have data: pull if cloud has more points / is newer
        const cloudPts = (cloud.scores || []).reduce((sum: number, s: any) => sum + (s.points || 0), 0);
        const localPts = localScores.reduce((sum: number, s: any) => sum + (s.points || 0), 0);
        if (cloudPts > localPts || (cloud.updated_at && cloud.updated_at > this.lastLocalUpdate)) {
          this.applyCloudState(cloud);
          this.showToast(`🎉 Synced with active host session (${cloud.teams.length} teams, ${cloudPts} pts).`);
        } else {
          await this.pushSilently();
        }
      }
    } catch {
      /* silent fail on network blip */
    } finally {
      this.busy.set(false);
    }
  }

  private applyCloudState(state: SyncedGameState) {
    if (!state || !state.teams) return;
    this.isApplyingRemote = true;
    try {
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
      this.cloudState.set(state);
      this.lastLocalUpdate = state.updated_at || Math.floor(Date.now() / 1000);
    } finally {
      setTimeout(() => {
        this.isApplyingRemote = false;
      }, 300);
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
      this.lastLocalUpdate = Math.floor(Date.now() / 1000);
    } catch {
      /* silent background backup */
    }
  }

  private startPolling() {
    if (this.pollTimer) return;
    this.pollTimer = setInterval(async () => {
      // Only poll when user is an active host and this tab is currently in focus:
      if (
        !this.auth.isHost() ||
        this.busy() ||
        this.isApplyingRemote ||
        typeof document === 'undefined' ||
        document.visibilityState !== 'visible'
      ) {
        return;
      }
      try {
        const cloud = await this.api.hostLoadSync(this.auth.token());
        if (!cloud || !cloud.updated_at) return;
        // Only update if cloud timestamp is newer than our local update:
        if (cloud.updated_at > this.lastLocalUpdate && cloud.teams && cloud.teams.length > 0) {
          const currentPts = this.scoring.entries().reduce((sum, s) => sum + (s.points || 0), 0);
          const cloudPts = (cloud.scores || []).reduce((sum: number, s: any) => sum + (s.points || 0), 0);
          if (
            cloudPts !== currentPts ||
            cloud.teams.length !== this.team.teams().length ||
            cloud.active_team_id !== this.team.activeTeamId()
          ) {
            this.applyCloudState(cloud);
          }
        }
      } catch {
        /* silent polling fail */
      }
    }, 5000);
  }

  private stopPolling() {
    clearInterval(this.pollTimer);
    this.pollTimer = null;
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
      this.lastLocalUpdate = res.state?.updated_at || Math.floor(Date.now() / 1000);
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
        this.error.set('No teams found in cloud session yet.');
        return;
      }

      this.applyCloudState(state);
      const totalPts = (state.scores || []).reduce((sum: number, s: any) => sum + (s.points || 0), 0);
      this.sound.correct();
      this.showToast(`🎉 Synced with Host session! Loaded ${state.teams.length} teams & ${totalPts} points.`);
      this.closeSyncModal();
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }
}
