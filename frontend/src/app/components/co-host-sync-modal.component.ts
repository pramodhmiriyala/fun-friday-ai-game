import { Component, computed, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HostSyncService } from '../services/host-sync.service';
import { TeamService } from '../services/team.service';
import { ScoringService } from '../services/scoring.service';

@Component({
  selector: 'app-co-host-sync-modal',
  standalone: true,
  imports: [CommonModule],
  template: `
    @if (sync.modalOpen()) {
      <div class="modal-backdrop pop-in" (click)="sync.closeSyncModal()">
        <div class="modal-card glass-pad" (click)="$event.stopPropagation()">
          <div class="d-flex justify-content-between align-items-center mb-3">
            <span class="sync-badge">☁️ CO-HOST CLOUD SYNC</span>
            <button class="close-btn" (click)="sync.closeSyncModal()" title="Close">✕</button>
          </div>

          <h3 class="modal-title grad-text">Sync Teams & Scores</h3>
          <p class="muted small mb-3">
            Transfer teams and live scores seamlessly between Host 1 and Host 2 across different laptops!
          </p>

          @if (sync.error()) {
            <div class="alert-neon mb-3 py-1 text-start small">{{ sync.error() }}</div>
          }

          <div class="comparison-grid mb-4">
            <!-- Cloud Status -->
            <div class="sync-card cloud-card">
              <div class="sc-header">
                <span class="sc-icon">☁️</span>
                <span class="sc-title">Cloud Backup</span>
              </div>
              @if (sync.cloudState(); as cs) {
                <div class="sc-stat">
                  <b class="text-white">{{ cs.teams ? cs.teams.length : 0 }}</b> Teams
                </div>
                <div class="sc-stat">
                  <b class="text-gold">{{ cloudPoints() }}</b> Total Points
                </div>
                <div class="sc-time muted">
                  {{ cs.updated_at ? 'Saved ' + formatTime(cs.updated_at) : 'No cloud backup yet' }}
                </div>
              } @else {
                <div class="sc-empty muted">Checking cloud backup…</div>
              }
            </div>

            <!-- Local Status -->
            <div class="sync-card local-card">
              <div class="sc-header">
                <span class="sc-icon">💻</span>
                <span class="sc-title">This Laptop</span>
              </div>
              <div class="sc-stat">
                <b class="text-white">{{ teams.teams().length }}</b> Teams
              </div>
              <div class="sc-stat">
                <b class="text-cyan">{{ localPoints() }}</b> Total Points
              </div>
              <div class="sc-time text-white-50">
                Active: {{ teams.activeTeam()?.name ?? 'None' }}
              </div>
            </div>
          </div>

          <div class="sync-actions">
            <button class="btn-neon btn-green sync-btn"
                    (click)="sync.pullFromCloud()"
                    [disabled]="sync.busy()"
                    id="btn-sync-pull">
              📥 Load from Cloud (Host 2: Pull Host 1's Scores)
            </button>
            <button class="btn-neon btn-pink sync-btn"
                    (click)="sync.pushToCloud()"
                    [disabled]="sync.busy()"
                    id="btn-sync-push">
              ☁️ Save to Cloud (Host 1: Backup for Host 2)
            </button>
            <button class="btn-ghost mt-2" (click)="sync.closeSyncModal()">
              Close
            </button>
          </div>
        </div>
      </div>
    }
  `,
  styles: `
    .modal-backdrop {
      position: fixed; inset: 0; background: rgba(7, 4, 26, 0.84);
      backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
      z-index: 10000; display: grid; place-items: center; padding: 1.2rem;
    }
    .modal-card {
      width: 100%; max-width: 520px; background: rgba(18, 12, 46, 0.96);
      border: 2px solid var(--purple); border-radius: 24px;
      box-shadow: 0 0 50px rgba(168, 85, 247, 0.45); text-align: center;
    }
    .sync-badge {
      font-size: .75rem; font-weight: 800; letter-spacing: .15em;
      color: var(--cyan); background: rgba(34, 211, 238, 0.12);
      border: 1px solid rgba(34, 211, 238, 0.3); padding: .25rem .75rem;
      border-radius: 999px;
    }
    .close-btn {
      background: transparent; border: none; color: var(--muted);
      font-size: 1.2rem; cursor: pointer; padding: .2rem .5rem;
      border-radius: 8px; transition: .2s;
    }
    .close-btn:hover { color: #fff; background: rgba(255, 255, 255, 0.1); }
    .modal-title { font-size: 1.5rem; font-weight: 900; margin-bottom: .4rem; }
    .comparison-grid {
      display: grid; grid-template-columns: 1fr 1fr; gap: .9rem; text-align: left;
    }
    .sync-card {
      background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 16px; padding: 1rem;
    }
    .cloud-card { border-color: rgba(34, 211, 238, 0.3); background: rgba(34, 211, 238, 0.04); }
    .local-card { border-color: rgba(168, 85, 247, 0.3); background: rgba(168, 85, 247, 0.04); }
    .sc-header { display: flex; align-items: center; gap: .4rem; margin-bottom: .6rem; }
    .sc-icon { font-size: 1.2rem; }
    .sc-title { font-weight: 800; font-size: .88rem; color: #fff; }
    .sc-stat { font-size: 1rem; margin-bottom: .25rem; }
    .sc-time { font-size: .75rem; margin-top: .4rem; }
    .text-gold { color: var(--gold); }
    .text-cyan { color: var(--cyan); }
    .sync-actions { display: flex; flex-direction: column; gap: .65rem; }
    .sync-btn { width: 100%; padding: .85rem 1.2rem; font-size: .95rem; }
  `,
})
export class CoHostSyncModalComponent {
  readonly sync = inject(HostSyncService);
  readonly teams = inject(TeamService);
  readonly scoring = inject(ScoringService);

  readonly localPoints = computed(() => {
    return this.scoring.entries().reduce((sum, e) => sum + (e.points || 0), 0);
  });

  readonly cloudPoints = computed(() => {
    const cs = this.sync.cloudState();
    if (!cs || !cs.scores) return 0;
    return cs.scores.reduce((sum: number, e: any) => sum + (e.points || 0), 0);
  });

  formatTime(ts: number): string {
    if (!ts) return 'just now';
    const diff = Math.floor(Date.now() / 1000) - ts;
    if (diff < 60) return 'a few seconds ago';
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    return `${Math.floor(diff / 3600)}h ago`;
  }
}
