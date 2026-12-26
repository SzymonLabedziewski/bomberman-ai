"""System nagród V2 dla treningu Pure AI (nieujemny dynamiczny PBRS + anti-camping + 2P-4P).

Używany WYŁĄCZNIE podczas treningu w środowisku RL; w czasie meczu bot nie wywołuje tego modułu.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from bomberman.ai.danger import default_horizon, escape_path, in_danger, predict
from bomberman.engine.state import BOX, EMPTY, WALL
from bomberman.realtime.bots import discrete_state
from bomberman.realtime.engine import DIR4, RtGame
from bomberman.realtime.obs_rt import compute_aux_threat_targets


@dataclass(frozen=True)
class RewardConfig:
    """Wartości po biegu v3. Wcześniej strata na samobójstwie wynosiła ok. 0.7 (życie kosztowało -0.0025 na krok),
    a przeżyta bomba dawała ok. +0.07 premii, więc bot zatrzymał się na 7% śmiertelnych bomb: tyle się opłacało.
    """

    gamma: float = 0.995   # musi być równa gamma w PPO (inaczej PBRS zmienia optymalną politykę)
    win_active: float = 1.50
    win_passive: float = -0.10
    loss_enemy: float = -1.00
    draw_timeout: float = -1.15
    self_kill_extra: float = -0.60
    frag_bonus_2p: float = 0.25
    frag_bonus_ffa: float = 0.40
    step_time_penalty: float = -0.0010

    w_safe: float = 0.25
    w_ctrl: float = 0.12
    w_enemy: float = 0.15
    w_box: float = 0.08

    box_reward: float = 0.05
    box_cap: int = 12
    pickup_reward: float = 0.10
    pickup_cap: int = 8
    bomb_threat_reward: float = 0.06
    bomb_threat_cap: int = 4
    bomb_trap_reward: float = 0.25
    bomb_trap_cap: int = 2
    chain_reward: float = 0.15
    chain_cap: int = 3
    kick_throw_reward: float = 0.15
    kick_throw_cap: int = 4
    kick_throw_cooldown_s: float = 2.0
    suicide_bomb_penalty: float = -0.40
    empty_bomb_penalty: float = -0.08
    idle_penalty: float = -0.005
    osc_penalty: float = -0.015

    shaping_clip: float = 0.50


def anneal_weights(progress: float) -> tuple[float, float, float]:
    """Zwraca (alpha_pbrs, alpha_events, alpha_anti_osc) dla postępu treningu p w [0, 1]."""
    p = max(0.0, min(1.0, float(progress)))
    if p < 0.20:
        return 1.0, 1.0, 1.0
    if p < 0.70:
        t = (p - 0.20) / 0.50
        return 1.0 - 0.80 * t, 1.0 - 0.75 * t, max(0.0, 1.0 - 1.25 * t)
    t = (p - 0.70) / 0.30
    cos_decay = 0.5 * (1.0 + math.cos(math.pi * t))
    return 0.20 * cos_decay, 0.05 + 0.20 * cos_decay, 0.0


def placement_reward(rank: int, n_players: int, cfg: RewardConfig) -> float:
    """Liniowa nagroda rankingowa dla 2P-4P: 1. miejsce = win_active, ostatnie = loss_enemy."""
    if n_players <= 1:
        return cfg.win_active
    frac = (rank - 1) / float(n_players - 1)
    return cfg.win_active + (cfg.loss_enemy - cfg.win_active) * frac


@dataclass
class _PlayerTracker:
    real_bombs: int = 0
    real_kicks: int = 0
    real_throws: int = 0
    boxes_credit: int = 0
    pickups_credit: int = 0
    threats_credit: int = 0
    traps_credit: int = 0
    chains_credit: int = 0
    kt_credit: int = 0
    last_kt_time: float = -10.0
    prev_phi: float = 0.0
    prev_alpha_pbrs: float = 1.0
    cell_hist: deque[tuple[int, int]] = field(default_factory=lambda: deque(maxlen=4))
    unique_cells: set[tuple[int, int]] = field(default_factory=set)
    death_step: int | None = None
    self_killed: bool = False
    shaping_abs_sum: float = 0.0
    terminal_abs_sum: float = 0.0


class RewardShaper:
    """Stanowy kalkulator nagród V2 na potrzeby pojedynczego epizodu treningowego."""

    def __init__(self, cfg: RewardConfig | None = None) -> None:
        self.cfg = cfg or RewardConfig()
        self.trackers: dict[int, _PlayerTracker] = {}
        self.n_players: int = 2

    def reset(self, game: RtGame, progress: float = 0.0) -> None:
        self.n_players = len(game.state.players)
        alpha_pbrs, _, _ = anneal_weights(progress)
        threat_map = compute_aux_threat_targets(game)
        self.trackers = {}
        for p in game.state.players:
            tr = _PlayerTracker()
            tr.prev_phi = self._potential(game, p.id, threat_map) if p.alive else 0.0
            tr.prev_alpha_pbrs = alpha_pbrs
            tr.cell_hist.append(p.cell)
            tr.unique_cells.add(p.cell)
            self.trackers[p.id] = tr

    def _potential(self, game: RtGame, pid: int, threat_map: np.ndarray) -> float:
        """Nieujemna funkcja potencjału Phi(s) w [0, sum(w)], Phi(dead) = 0."""
        s = game.state
        p = s.players[pid]
        if not p.alive:
            return 0.0
        w, h = s.width, s.height
        off_x = (threat_map.shape[2] - w) // 2
        off_y = (threat_map.shape[1] - h) // 2
        cx, cy = p.cell
        tx, ty = off_x + cx, off_y + cy

        in_bounds = 0 <= ty < threat_map.shape[1] and 0 <= tx < threat_map.shape[2]
        urg = float(threat_map[1, ty, tx]) if in_bounds else 0.0
        in_thr = (float(threat_map[0, ty, tx]) > 0.5) if in_bounds else False
        if not in_thr:
            phi_safe = 1.0
        else:
            free_nbrs = sum(1 for dx, dy in DIR4 if game._free_cell(cx + dx, cy + dy))
            phi_safe = max(0.0, (1.0 - urg) * 0.5 * min(1.0, free_nbrs / 2.0))

        dist: dict[tuple[int, int], int] = {(cx, cy): 0}
        q = deque([(cx, cy)])
        safe_within_5 = 0
        box_dist = 14
        while q:
            ux, uy = q.popleft()
            d = dist[(ux, uy)]
            if d <= 5:
                utx, uty = off_x + ux, off_y + uy
                if threat_map[0, uty, utx] < 0.5:
                    safe_within_5 += 1
            if d >= 14:
                continue
            for dx, dy in DIR4:
                nx, ny = ux + dx, uy + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                val = s.grid[ny * w + nx]
                if val == BOX:
                    if d < box_dist:
                        box_dist = d
                    continue
                if val != EMPTY or (nx, ny) in dist:
                    continue
                if game._bomb_in_cell(nx, ny) is not None and (nx, ny) != (cx, cy):
                    continue
                dist[(nx, ny)] = d + 1
                q.append((nx, ny))

        phi_ctrl = min(1.0, safe_within_5 / 16.0)
        phi_box = max(0.0, 1.0 - box_dist / 14.0)

        enemy_d = 14
        for other in s.players:
            if other.id == pid or not other.alive:
                continue
            oc = other.cell
            if oc in dist:
                enemy_d = min(enemy_d, dist[oc])
            else:
                manh = abs(oc[0] - cx) + abs(oc[1] - cy)
                enemy_d = min(enemy_d, min(14, manh + 2))
        phi_enemy = max(0.0, 1.0 - enemy_d / 14.0)

        c = self.cfg
        return c.w_safe * phi_safe + c.w_ctrl * phi_ctrl + c.w_enemy * phi_enemy + c.w_box * phi_box

    def compute(
        self,
        game: RtGame,
        actions: dict[int, int],
        events: list[dict[str, Any]],
        progress: float,
    ) -> tuple[dict[int, float], dict[str, Any]]:
        """Wylicza nagrody krokowe i terminalne dla wszystkich graczy oraz metryki diagnostyczne."""
        c = self.cfg
        alpha_pbrs, alpha_ev, alpha_osc = anneal_weights(progress)
        threat_map = compute_aux_threat_targets(game)
        rewards = {pid: 0.0 for pid in range(self.n_players)}
        shaping_step = {pid: 0.0 for pid in range(self.n_players)}
        terminal_step = {pid: 0.0 for pid in range(self.n_players)}

        explosions_in_step = [e for e in events if e["type"] == "explosion"]
        chain_owners: set[int] = set()
        if len(explosions_in_step) >= 2:
            for e in explosions_in_step:
                chain_owners.add(int(e["player"]))

        for e in events:
            kind = e["type"]
            if kind == "bomb":
                pid = int(e["player"])
                tr = self.trackers[pid]
                tr.real_bombs += 1
                shaping_step[pid] += self._score_placed_bomb(game, pid, int(e["x"]), int(e["y"]), alpha_ev)
            elif kind == "box":
                for owner in (e.get("owners") or []):
                    oid = int(owner)
                    if oid in self.trackers:
                        tr = self.trackers[oid]
                        if tr.boxes_credit < c.box_cap:
                            tr.boxes_credit += 1
                            shaping_step[oid] += c.box_reward * alpha_ev
            elif kind == "pickup":
                pid = int(e["player"])
                if e.get("effective", True) and pid in self.trackers:
                    tr = self.trackers[pid]
                    if tr.pickups_credit < c.pickup_cap:
                        tr.pickups_credit += 1
                        shaping_step[pid] += c.pickup_reward * alpha_ev
            elif kind in ("kick", "throw"):
                pid = int(e["player"])
                if pid in self.trackers:
                    tr = self.trackers[pid]
                    if kind == "kick":
                        tr.real_kicks += 1
                    else:
                        tr.real_throws += 1
                    if (
                        tr.kt_credit < c.kick_throw_cap
                        and game.state.time - tr.last_kt_time >= c.kick_throw_cooldown_s
                        and self._is_useful_kick_or_throw(game, pid, e)
                    ):
                        tr.kt_credit += 1
                        tr.last_kt_time = game.state.time
                        shaping_step[pid] += c.kick_throw_reward * alpha_ev
            elif kind == "death":
                pid = int(e["player"])
                tr = self.trackers[pid]
                if tr.death_step is None:
                    tr.death_step = game.state.steps
                by_self = bool(e.get("by_self", False))
                tr.self_killed = tr.self_killed or by_self
                killers = [int(k) for k in (e.get("killers") or []) if int(k) != pid]
                if killers and not by_self:
                    frag_val = c.frag_bonus_2p if self.n_players == 2 else c.frag_bonus_ffa
                    share = frag_val / len(killers)
                    for k in killers:
                        if k in terminal_step and game.state.players[k].alive:
                            terminal_step[k] += share

        if chain_owners and any(e["type"] in ("box", "death") for e in events):
            for pid in chain_owners:
                if pid in self.trackers and game.state.players[pid].alive:
                    tr = self.trackers[pid]
                    if tr.chains_credit < c.chain_cap:
                        tr.chains_credit += 1
                        shaping_step[pid] += c.chain_reward * alpha_ev

        done = game.done
        for p in game.state.players:
            pid = p.id
            tr = self.trackers[pid]
            was_alive = tr.death_step is None or tr.death_step == game.state.steps
            if not was_alive:
                continue

            if p.alive and not done:
                new_phi = self._potential(game, pid, threat_map)
                pbrs = c.gamma * alpha_pbrs * new_phi - tr.prev_alpha_pbrs * tr.prev_phi
                tr.prev_phi = new_phi
                tr.prev_alpha_pbrs = alpha_pbrs
                shaping_step[pid] += pbrs

                rewards[pid] += c.step_time_penalty

                cell = p.cell
                tr.unique_cells.add(cell)
                if alpha_osc > 0.0:
                    w = game.state.width
                    off_x = (threat_map.shape[2] - w) // 2
                    off_y = (threat_map.shape[1] - game.state.height) // 2
                    in_thr = threat_map[0, off_y + cell[1], off_x + cell[0]] > 0.5
                    has_own_bomb = any(b.owner == pid for b in game.state.bombs)
                    if actions.get(pid, 0) == 0 and not in_thr and not has_own_bomb:
                        shaping_step[pid] += c.idle_penalty * alpha_osc
                    if len(tr.cell_hist) >= 2 and cell == tr.cell_hist[-2] and cell != tr.cell_hist[-1] and not in_thr:
                        shaping_step[pid] += c.osc_penalty * alpha_osc
                tr.cell_hist.append(cell)
            else:
                pbrs = 0.0 - tr.prev_alpha_pbrs * tr.prev_phi
                tr.prev_phi = 0.0
                tr.prev_alpha_pbrs = alpha_pbrs
                shaping_step[pid] += pbrs

        if done:
            alive_ids = [p.id for p in game.state.players if p.alive]
            is_timeout_draw = game.winner == -1 and len(alive_ids) >= 2
            if is_timeout_draw:
                for pid in alive_ids:
                    terminal_step[pid] += c.draw_timeout
            elif game.winner == -1:
                for p in game.state.players:
                    tr = self.trackers[p.id]
                    if tr.death_step == game.state.steps:
                        terminal_step[p.id] += c.draw_timeout
                        if tr.self_killed:
                            terminal_step[p.id] += c.self_kill_extra
            elif game.winner is not None and 0 <= game.winner < self.n_players:
                wid = int(game.winner)
                tr_w = self.trackers[wid]
                active_ops = tr_w.real_bombs + tr_w.real_kicks + tr_w.real_throws
                terminal_step[wid] += c.win_active if active_ops > 0 else c.win_passive

        died_now = [pid for pid, tr in self.trackers.items() if tr.death_step == game.state.steps]
        if died_now and not (done and game.winner == -1 and not any(p.alive for p in game.state.players)):
            alive_cnt = sum(1 for p in game.state.players if p.alive)
            ranks = list(range(alive_cnt + 1, alive_cnt + len(died_now) + 1))
            avg_rank_r = sum(placement_reward(r, self.n_players, c) for r in ranks) / len(ranks)
            for pid in died_now:
                terminal_step[pid] += avg_rank_r
                if self.trackers[pid].self_killed:
                    terminal_step[pid] += c.self_kill_extra

        shaping_share_by_pid: dict[int, float] = {}
        for pid in range(self.n_players):
            s_clipped = float(np.clip(shaping_step[pid], -c.shaping_clip, c.shaping_clip))
            rewards[pid] += s_clipped + terminal_step[pid]
            tr = self.trackers[pid]
            tr.shaping_abs_sum += abs(s_clipped)
            tr.terminal_abs_sum += abs(terminal_step[pid])
            shaping_share_by_pid[pid] = tr.shaping_abs_sum / max(1e-6, tr.shaping_abs_sum + tr.terminal_abs_sum)

        diag: dict[str, Any] = {
            "alpha_pbrs": alpha_pbrs,
            "alpha_ev": alpha_ev,
            "shaping_share": shaping_share_by_pid,
            "threat_map": threat_map,   # do ponownego użycia jako etykieta głowicy pomocniczej
        }
        return rewards, diag

    def _score_placed_bomb(self, game: RtGame, pid: int, bx: int, by: int, alpha_ev: float) -> float:
        c = self.cfg
        tr = self.trackers[pid]
        d_state = discrete_state(game, me=pid)
        h = default_horizon(game.game_cfg, d_state)
        tl = predict(d_state, h, game.game_cfg, absent=pid)
        if escape_path(d_state, pid, tl, game.game_cfg) is None:
            return c.suicide_bomb_penalty * max(0.20, alpha_ev)

        s = game.state
        w, h_grid = s.width, s.height
        rad = s.players[pid].stats.radius
        has_box = False
        has_chain = False
        blast = {(bx, by)}
        for dx, dy in DIR4:
            cx, cy = bx, by
            for _ in range(rad):
                cx += dx
                cy += dy
                if not (0 <= cx < w and 0 <= cy < h_grid):
                    break
                v = s.grid[cy * w + cx]
                if v == WALL:
                    break
                blast.add((cx, cy))
                if v == BOX:
                    has_box = True
                    break
                if game._bomb_in_cell(cx, cy) is not None:
                    has_chain = True
                    break

        bonus = 0.0
        threatens_enemy = False
        for opp in s.players:
            if opp.id == pid or not opp.alive:
                continue
            opp_cell = d_state.player_cell(opp.id)
            # Premia tylko za zagrożenie od TEJ bomby (albo łańcucha), nie za cudzą bombę obok rywala
            if (opp.cell in blast or has_chain) and in_danger(tl, opp_cell):
                threatens_enemy = True
                opp_esc = escape_path(d_state, opp.id, tl, game.game_cfg)
                if opp_esc is None and tr.traps_credit < c.bomb_trap_cap:
                    tr.traps_credit += 1
                    bonus += c.bomb_trap_reward * alpha_ev
                elif tr.threats_credit < c.bomb_threat_cap:
                    tr.threats_credit += 1
                    bonus += c.bomb_threat_reward * alpha_ev

        if bonus > 0.0:
            return bonus
        if has_box or has_chain:
            return 0.0
        near_enemy = any(
            abs(opp.cell[0] - bx) + abs(opp.cell[1] - by) <= rad + 2
            for opp in s.players
            if opp.id != pid and opp.alive
        )
        if not near_enemy and not threatens_enemy:
            return c.empty_bomb_penalty * alpha_ev
        return 0.0

    def _is_useful_kick_or_throw(self, game: RtGame, pid: int, event: dict[str, Any]) -> bool:
        me = game.state.players[pid]
        if not me.alive:
            return False
        tx = float(event.get("tx", event.get("x", me.x)))
        ty = float(event.get("ty", event.get("y", me.y)))
        dist_me = abs(tx - me.x) + abs(ty - me.y)
        best_enemy = min(
            (abs(tx - o.x) + abs(ty - o.y) for o in game.state.players if o.id != pid and o.alive),
            default=99.0,
        )
        return (best_enemy + 0.5 < dist_me) or (dist_me >= 2.0)
