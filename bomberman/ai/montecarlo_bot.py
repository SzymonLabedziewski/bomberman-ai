"""Bot Monte Carlo oparty wyłącznie na losowych przebiegach silnika.

Każda legalna akcja jest oceniana przez losowe kontynuacje gry. Próby używają
tych samych reguł `step()` co zwykły mecz. Bot nie wyznacza ścieżek, nie
przewiduje zagrożeń osobnym modułem i nie korzysta z Plannera.

Stały budżet symulacji ogranicza zużycie CPU i energii. Wartość `rollouts`
oznacza łączną liczbę przebiegów na decyzję, dzieloną adaptacyjnie między
akcje korzenia metodą UCB1.
"""

from __future__ import annotations

import math
import random
from typing import Any

from bomberman.ai.base import BaseBot
from bomberman.ai.rt_physics import rt_step_cfg_for_bombs
from bomberman.ai.telemetry import set_debug
from bomberman.config import GameConfig
from bomberman.engine.rules import legal_actions, step
from bomberman.engine.state import Action, BOX, DIRECTIONS, GameState
from bomberman.realtime.items import POWERUPS
from bomberman.realtime.state import RtItem

MAX_ROLLOUTS = 128
MAX_DEPTH = 12
RT_MAX_STEP_BUDGET = 192
RT_MIN_STEP_BUDGET = 48


class MonteCarloBot(BaseBot):
    """Losowe rollouty z ograniczoną adaptacyjną alokacją próbek."""

    name = "montecarlo"
    handles_items = True

    def __init__(self, cfg: GameConfig, seed: int = 0, rollouts: int = 64, depth: int = 8,
                 *, realtime: bool = False) -> None:
        super().__init__(cfg, seed)
        if not 1 <= rollouts <= MAX_ROLLOUTS or not 1 <= depth <= MAX_DEPTH:
            raise ValueError(f"rollouts musi być 1–{MAX_ROLLOUTS}, depth 1–{MAX_DEPTH}")
        self.rollouts = int(rollouts)
        self.depth = int(depth)
        self.realtime = bool(realtime)
        self._throw_rng = random.Random(int(seed) ^ 0x5A5A5A5A)
        self._throw_eval_cache_key: tuple | None = None
        self._throw_eval_cache_time = -math.inf
        self._throw_eval_cache_result = False

    @staticmethod
    def _fast_clone(state: GameState) -> GameState:
        """Lekka kopia stanu na potrzeby rolloutów (bez kosztownego copy.deepcopy(state.rt))."""
        rt_copy = None
        if state.rt is not None:
            rt_copy = dict(state.rt)
            if "player_speeds" in rt_copy and isinstance(rt_copy["player_speeds"], list):
                rt_copy["player_speeds"] = list(rt_copy["player_speeds"])
        items_copy = None
        if state.items is not None:
            items_copy = [
                RtItem(it.id, it.kind, it.x, it.y, getattr(it, "protect", 0.0), getattr(it, "spawn_step", -1))
                for it in state.items
            ]
        return GameState(
            state.width, state.height, state.grid[:],
            [p.copy() for p in state.players],
            [b.copy() for b in state.bombs],
            [o.copy() for o in state.obstacles],
            dict(state.flames), dict(state.flame_info),
            state.tick, state.next_bomb_id, state.done, state.winner,
            state.floor, items_copy, rt_copy,
        )

    def _step(self, state: GameState, me: int, actions: list[Action], rng: random.Random | None = None) -> int:
        cfg = rt_step_cfg_for_bombs(self.cfg, state) if state.rt is not None else self.cfg
        need_new_fuse = bool(state.rt and int(state.rt.get("new_bomb_fuse", 0)) > 0)
        old_ids = {b.id for b in state.bombs} if need_new_fuse else None
        w = state.width
        flames = state.flames
        might_detonate = any(
            b.timer <= 1
            or (flames and (b.vx or b.vy or (int(b.y + 0.5) * w + int(b.x + 0.5)) in flames))
            for b in state.bombs
        )
        boxes_before = {cell for cell, value in enumerate(state.grid) if value == BOX} if might_detonate else None
        step(state, actions, cfg, record=False)
        if need_new_fuse and old_ids is not None and state.rt:
            fuse = int(state.rt.get("new_bomb_fuse", 0))
            for bomb in state.bombs:
                if bomb.id not in old_ids:
                    bomb.timer = min(bomb.timer, fuse)
        me_boxes = 0
        if boxes_before:
            broken = [cell for cell in boxes_before if state.grid[cell] != BOX]
            if broken:
                me_bit = 1 << me
                me_boxes = sum(1 for cell in broken if state.flame_info.get(cell, 0) & me_bit)
                if state.rt and state.rt.get("powerups_enabled"):
                    self._spawn_sampled_items(state, set(broken), rng=rng)
        self._advance_items(state)
        return me_boxes

    def _spawn_sampled_items(
        self,
        state: GameState,
        boxes_before: set[int],
        rng: random.Random | None = None,
    ) -> None:
        """Losuje ulepszenia dopiero po zniszczeniu skrzyni, według jawnych ustawień meczu."""
        rt = state.rt or {}
        kinds = tuple(str(kind) for kind in (rt.get("powerup_kinds") or ()))
        rate = float(rt.get("powerup_rate", 0.0))
        if not kinds or rate <= 0.0:
            return
        broken = sorted(cell for cell in boxes_before if state.grid[cell] != BOX)
        if not broken:
            return
        gen = self.rng if rng is None else rng
        kind_weights = [POWERUPS[k].weight if k in POWERUPS else 1.0 for k in kinds]
        next_id = max(
            int(rt.get("next_item_id", 0)),
            max((int(getattr(item, "id", -1)) for item in (state.items or [])), default=-1) + 1,
        )
        for cell in broken:
            if gen.random() >= rate:
                continue
            kind = gen.choices(kinds, weights=kind_weights, k=1)[0]
            state.items = list(state.items or [])
            state.items.append(
                RtItem(next_id, kind, cell % state.width, cell // state.width, protect=0.0, spawn_step=state.tick)
            )
            next_id += 1
        rt["next_item_id"] = next_id

    def _advance_items(self, state: GameState) -> None:
        """Simuluje jawne ulepszenia realtime i ich przejęcie przez pierwszego gracza."""
        if not state.items:
            return
        rt = state.rt or {}
        tick_s = float(rt.get("tick_seconds", 0.3))
        max_bombs = int(rt.get("max_bombs_cap", 6))
        max_radius = int(rt.get("max_radius_cap", 6))
        max_speed = float(rt.get("max_speed", 6.4))
        speed_step = float(rt.get("speed_step", 0.6))
        speeds = rt.get("player_speeds")
        items = list(state.items)
        for item in items:
            item.protect = max(0.0, float(getattr(item, "protect", 0.0)) - tick_s)
        burning = set(state.flames)
        items = [
            item for item in items
            if item.protect > 0.0
            or getattr(item, "spawn_step", -1) == state.tick
            or int(item.y) * state.width + int(item.x) not in burning
        ]

        # Realtime obraca kolejność przy równoczesnym wejściu na ten sam kafel.
        n_players = len(state.players)
        first = state.tick % max(1, n_players)
        for offset in range(n_players):
            p = state.players[(first + offset) % n_players]
            if not p.alive:
                continue
            cell = state.player_cell(p.id)
            for item in list(items):
                if int(item.y) * state.width + int(item.x) != cell:
                    continue
                kind = str(item.kind)
                if kind == "bomb_up":
                    value = p.effective_max_bombs(self.cfg)
                    if value < max_bombs:
                        p.custom_max_bombs = value + 1
                elif kind == "fire_up":
                    value = p.effective_bomb_radius(self.cfg)
                    if value < max_radius:
                        p.custom_bomb_radius = value + 1
                elif kind == "kick":
                    p.can_kick = True
                elif kind == "throw":
                    p.can_throw = min(2, int(p.can_throw or 0) + 1)
                elif kind == "speed_up" and isinstance(speeds, list) and p.id < len(speeds):
                    speeds[p.id] = min(max_speed, float(speeds[p.id]) + speed_step)
                items.remove(item)
        state.items = items

    def _power_value(self, state: GameState, pid: int) -> float:
        """Wartość umiejętności w rolloutach; przewaga pozycyjna nadal rozstrzyga przez wynik gry."""
        p = state.players[pid]
        value = 0.22 * (p.effective_max_bombs(self.cfg) - 1)
        value += 0.22 * (p.effective_bomb_radius(self.cfg) - 1)
        value += 0.16 if p.has_kick(self.cfg) else 0.0
        value += 0.16 if p.has_throw(self.cfg) else 0.0
        rt = state.rt or {}
        speeds = rt.get("player_speeds") or []
        if pid < len(speeds):
            base = float(rt.get("base_speed", 4.0))
            value += 0.12 * max(0.0, (float(speeds[pid]) - base) / max(0.1, float(rt.get("speed_step", 0.6))))
        return min(1.0, value)

    def _budget(self, state: GameState) -> tuple[int, int]:
        """Dobiera szerokość i horyzont: w klasyku szanuje `rollouts`/`depth`, w RT nie głodzi UCB1."""
        max_timer = max(
            [player.effective_bomb_timer(self.cfg) for player in state.players if player.alive]
            + [bomb.timer for bomb in state.bombs],
            default=self.cfg.bomb_timer,
        )
        if not self.realtime:
            # Rozszerz horyzont ponad self.depth wyłącznie dla niestandardowego dłuższego zapalnika gracza.
            if max_timer > self.cfg.bomb_timer and self.depth < max_timer + 1:
                depth = min(MAX_DEPTH, max_timer + 1)
                rollouts = max(2, min(self.rollouts, (self.rollouts * self.depth) // max(1, depth)))
                return rollouts, depth
            return self.rollouts, self.depth

        area = max(1, state.width * state.height)
        alive = max(2, sum(player.alive for player in state.players))
        n_bombs = len(state.bombs)
        has_hazard = n_bombs > 0 or bool(state.flames)

        base_budget = self.rollouts * self.depth
        rt_cap = min(RT_MAX_STEP_BUDGET, max(base_budget, 24))
        # Większe mapy oszczędzają CPU w spokoju (<=120 ops na 15x15), ale obecność bomb ZWIĘKSZA budżet taktyczny.
        calm_scale = math.sqrt(area / 64.0) * (1.0 + 0.12 * max(0, alive - 2))
        calm_budget = int(max(min(rt_cap, RT_MIN_STEP_BUDGET), min(rt_cap, rt_cap / max(1.0, calm_scale))))
        if has_hazard:
            hazard_boost = 1.0 + min(0.65, 0.20 * n_bombs + (0.15 if state.flames else 0.0))
            budget = int(min(rt_cap, max(calm_budget, round(calm_budget * hazard_boost))))
        else:
            budget = calm_budget

        min_fuse_depth = min(MAX_DEPTH, max_timer + 1)
        depth_cap = min(MAX_DEPTH, max(self.depth, min_fuse_depth))
        # Zadbaj o co najmniej 12 rolloutów (gdy budżet pozwala), aby UCB1 miał realne iteracje adaptacyjne.
        min_rollouts_target = min(self.rollouts, 12) if budget >= 48 else min(self.rollouts, 6)
        max_depth_for_ucb = max(4, budget // max(1, min_rollouts_target))
        depth = min(depth_cap, max(4, min(min_fuse_depth, max_depth_for_ucb)))
        rollouts = max(min_rollouts_target, min(MAX_ROLLOUTS, budget // max(1, depth)))
        if rollouts * depth > rt_cap:
            rollouts = max(6, rt_cap // max(1, depth))
        return rollouts, depth

    def _rollout(
        self,
        root: GameState,
        me: int,
        first: Action,
        depth_limit: int | None = None,
        rng: random.Random | None = None,
    ) -> float:
        gen = self.rng if rng is None else rng
        sim = self._fast_clone(root)
        depth_limit = self.depth if depth_limit is None else depth_limit
        total = 0.0
        discount = 1.0
        w = sim.width
        for depth in range(depth_limit):
            actions = [Action.STAY] * len(sim.players)
            flames = sim.flames
            for pid, player in enumerate(sim.players):
                if not player.alive:
                    continue
                legal = legal_actions(sim, pid, self.cfg)
                if pid == me and depth == 0:
                    actions[pid] = first
                elif legal:
                    if flames:
                        here = sim.player_cell(pid)
                        non_flame = [
                            a for a in legal
                            if (here + DIRECTIONS[a][1] * w + DIRECTIONS[a][0] if a in DIRECTIONS else here) not in flames
                        ]
                        actions[pid] = gen.choice(non_flame or legal)
                    else:
                        actions[pid] = gen.choice(legal)

            me_boxes = self._step(sim, me, actions, rng=gen)
            if me_boxes > 0:
                total += discount * min(0.03, me_boxes * 0.006)
            discount *= 0.985

            if sim.done:
                if sim.winner == me:
                    return total + discount
                if sim.winner == -1:
                    return total + discount * 0.05
                return total - discount

            if not sim.players[me].alive:
                return total - discount

        # Ocenę nieukończonego przebiegu wyznaczają stan gry i zdarzenia.
        living_opponents = sum(p.alive for p in sim.players if p.id != me)
        initial_opponents = max(1, len(sim.players) - 1)
        survival = 0.20 + 0.12 * (initial_opponents - living_opponents) / initial_opponents
        enemies = [p.id for p in sim.players if p.id != me and p.alive]
        strongest_enemy = max((self._power_value(sim, pid) for pid in enemies), default=0.0)
        power_edge = self._power_value(sim, me) - strongest_enemy
        return total + discount * (survival + max(-0.15, min(0.15, 0.12 * power_edge)))

    def decide_throw(self, game: Any, pid: int) -> bool:
        """W RT porównuje rzut z pozostawieniem bomby przez losowe rollouty silnika."""
        if not self.realtime:
            return False
        from bomberman.realtime.bots import discrete_state

        player = game.state.players[pid]
        if not player.stats.can_throw or player.throw_cd > 0.0:
            return False
        cx, cy = player.cell
        bomb = game._bomb_in_cell(cx, cy)
        if bomb is None or bomb.moving or bomb.flight is not None:
            return False
        dx, dy = player.face
        target = game._find_landing(cx, cy, dx, dy, game._throw_reach(player), bomb)
        if target is None:
            return False

        key = (
            getattr(game, "_cache_game_id", id(game)),
            bomb.id,
            player.cell,
            player.face,
            hash(bytes(game.state.grid)),
            tuple((b.id, b.cell, round(b.fuse, 2), b.moving, b.flight is not None) for b in game.state.bombs),
            tuple(sorted(game.state.flames.keys())),
            tuple((other.id, other.cell, other.alive) for other in game.state.players),
        )
        now = float(game.state.time)
        dt_cache = now - self._throw_eval_cache_time
        if key == self._throw_eval_cache_key and 0.0 <= dt_cache < 0.15:
            return self._throw_eval_cache_result

        state = discrete_state(game, me=pid)
        thrown = self._fast_clone(state)
        sim_bomb = next((item for item in thrown.bombs if item.id == bomb.id), None)
        if sim_bomb is None:
            return False
        tick_seconds = max(1e-6, float((state.rt or {}).get("tick_seconds", 0.3)))
        flight_seconds = float((state.rt or {}).get("throw_seconds", 0.35))
        flight_ticks = max(1, int(round(flight_seconds / tick_seconds)))
        # Podczas lotu rzucona bomba nie blokuje pola docelowego i nie detonuje łańcuchowo przed lądowaniem.
        thrown.bombs = [item for item in thrown.bombs if item.id != bomb.id]
        for _ in range(flight_ticks):
            if thrown.done or not thrown.players[pid].alive:
                break
            self._step(thrown, pid, [Action.STAY] * len(thrown.players), rng=self._throw_rng)
        sim_bomb.x, sim_bomb.y = float(target[0]), float(target[1])
        sim_bomb.vx = sim_bomb.vy = 0.0
        sim_bomb.moved = True
        sim_bomb.timer = max(1, sim_bomb.timer - flight_ticks)
        thrown.bombs.append(sim_bomb)

        samples, depth = self._budget(state)
        samples = min(8, max(4, samples // 4))
        keep_value = (
            sum(self._rollout(state, pid, Action.STAY, depth, rng=self._throw_rng) for _ in range(samples))
            / samples
        )
        throw_value = (
            sum(self._rollout(thrown, pid, Action.STAY, depth, rng=self._throw_rng) for _ in range(samples))
            / samples
        )
        result = throw_value > keep_value
        self._throw_eval_cache_key = key
        self._throw_eval_cache_time = now
        self._throw_eval_cache_result = result
        return result

    def act(self, state: GameState, me: int) -> Action:
        player = state.players[me]
        if not player.alive or player.stunned:
            set_debug(self, family="search", ops=0, detail="stunned", mode="stunned",
                      rationale="martwy albo w trakcie odrzutu")
            return Action.STAY

        legal = legal_actions(state, me, self.cfg)
        if len(legal) == 1:
            action = legal[0]
            set_debug(self, family="search", ops=0, detail="one_legal_action", mode="montecarlo",
                      values={action.name: 0.0}, rationale=f"jedyna legalna akcja → {action.name}")
            return action

        rollout_count, depth = self._budget(state)
        values = {action: 0.0 for action in legal}
        visits = {action: 0 for action in legal}
        ordered = list(legal)
        self.rng.shuffle(ordered)

        # Najpierw jedna próbka na akcję, potem UCB1 przydziela pozostały budżet.
        for i in range(rollout_count):
            if i < len(ordered):
                action = ordered[i]
            else:
                log_total = math.log(i + 1.0)
                action = max(
                    legal,
                    key=lambda a: values[a] / visits[a]
                    + math.sqrt(2.0 * log_total / visits[a]),
                )
            outcome = self._rollout(state, me, action, depth)
            visits[action] += 1
            values[action] += outcome

        means = {action: values[action] / max(1, visits[action]) for action in legal}
        best = max(means.values())
        tied = [action for action in legal if abs(means[action] - best) <= 1e-12]
        action = self.rng.choice(tied)
        shown = {a.name: round(means[a], 4) for a in legal}
        set_debug(self, family="search", ops=rollout_count * depth,
                  detail=f"random_rollouts={rollout_count},depth={depth}",
                  mode="montecarlo", values=shown,
                  rationale=f"najlepsza średnia z losowych przebiegów → {action.name}")
        return action
