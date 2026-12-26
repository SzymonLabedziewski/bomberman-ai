"""Bot B: wybór akcji na podstawie symulacji dalszej gry (Monte Carlo).

Dla każdej dozwolonej akcji bot rozgrywa K symulacji o głębokości D ticków tą samą funkcją
`step()`, której używa gra. W pierwszym ticku wykonuje badaną akcję, a potem gracze grają
zorientowaną na cele polityką symulacji: omijają strefy zagrożeń (_hot_cells), kontekstowo stawiają
bomby przy skrzyniach i wrogach, wykorzystują kopanie (has_kick) oraz kierują się w stronę celów
i nagród (state.items).

Stan końcowy i trajektoria rolloutu są oceniane wielokryterialną funkcją uwzględniającą przeżywalność,
aktywne zagrożenie przeciwnika w linii wzroku (trajectory threat bonus), zniszczenie przeszkód,
postęp w stronę rywala oraz adaptację do podłoży (lód, piasek).
Akcje są oceniane na tych samych ziarnach losowych (common random numbers).
"""

from __future__ import annotations

from collections import deque
import random

from bomberman.ai.base import BaseBot
from bomberman.ai.danger import default_horizon, has_escape, in_danger, predict
from bomberman.ai.features import attack_cells, box_neighbours
from bomberman.ai.opponents import alive_opponents, primary_opponent
from bomberman.ai.telemetry import set_debug
from bomberman.config import GameConfig
from bomberman.engine.rules import bomb_at, legal_actions, step
from bomberman.engine.state import BOX, DIRECTIONS, EMPTY, MOVES, WALL, Action, Cell, GameState

POLICY_LOOKAHEAD = 2


def _mc_terrain(state: GameState, cell: Cell) -> str:
    floor = getattr(state, "floor", None)
    if floor is not None and 0 <= cell < len(floor):
        return floor[cell]
    return "g"


def _root_distance_map(state: GameState, targets: set[Cell]) -> dict[Cell, int]:
    """Wielozródłowy BFS po polach EMPTY z deterministyczną kolejką."""
    w = state.width
    dist: dict[Cell, int] = {}
    queue = deque()
    for t in sorted(targets):
        if 0 <= t < len(state.grid) and state.grid[t] == EMPTY:
            dist[t] = 0
            queue.append(t)
    while queue:
        c = queue.popleft()
        d = dist[c]
        for delta in (-w, w, -1, 1):
            n = c + delta
            if 0 <= n < len(state.grid) and n not in dist:
                if state.grid[n] == EMPTY:
                    dist[n] = d + 1
                    queue.append(n)
    return dist


def is_bomb_tactical(state: GameState, me: int, cfg: GameConfig) -> bool:
    """Sprawdza, czy postawienie bomby w tym miejscu ma sens taktyczny:
    - zniszczy co najmniej jedną skrzynię w zasięgu ognia,
    - obejmie żywego przeciwnika w linii ognia (niezasłoniętego ścianą/skrzynią) lub przeciwnik jest tuż obok,
    - lub gracz ma kick i może kopnąć bombę w stronę przeciwnika.
    """
    p = state.players[me]
    here = state.player_cell(me)
    w = state.width
    rad = p.effective_bomb_radius(cfg)
    grid = state.grid
    opps = [o for o in state.players if o.id != me and o.alive]
    opp_cells = {state.player_cell(o.id) for o in opps}

    # Bezpośrednia bliskość przeciwnika (Manhattan <= 1)
    hx, hy = here % w, here // w
    for oc in sorted(opp_cells):
        if abs(oc % w - hx) + abs(oc // w - hy) <= 1:
            return True

    # Sprawdzenie 4 kierunków kardynalnych dla rażenia skrzyń lub przeciwników
    for delta in (-w, w, -1, 1):
        c = here
        for _ in range(rad):
            c += delta
            if not (0 <= c < len(grid)):
                break
            cell_val = grid[c]
            if cell_val == WALL:
                break
            if cell_val == BOX:
                return True
            if c in opp_cells:
                return True

    # Jeśli gracz ma kopanie, sprawdzamy czy w wolnym korytarzu w linii prostej jest przeciwnik
    if p.has_kick(cfg):
        for delta in (-w, w, -1, 1):
            c = here + delta
            while 0 <= c < len(grid):
                cell_val = grid[c]
                if cell_val != EMPTY:
                    break
                if c in opp_cells:
                    return True
                c += delta

    return False


def compute_mc_targets(state: GameState, me: int, cfg: GameConfig) -> tuple[set[Cell], dict[Cell, int]]:
    """Wyznacza cele osiągalne i graniczne dla gracza:
    - Jeśli korytarz do wroga jest otwarty: komórki ataku wokół rywala i jego bezpośrednie sąsiedztwo.
    - Jeśli droga jest zablokowana skrzyniami: skrzynie graniczne na styku z obszarem gracza,
      posortowane tak, by przebijać się w kierunku rywala.
    - Osiągalne power-upy ze state.items.
    """
    p = state.players[me]
    here = state.player_cell(me)
    w = state.width
    grid = state.grid

    # Wyznacz osiągalne pola przez EMPTY z aktualnej pozycji (flood-fill)
    reachable: set[Cell] = set()
    q = deque([here])
    reachable.add(here)
    while q:
        curr = q.popleft()
        for delta in (-w, w, -1, 1):
            n = curr + delta
            if 0 <= n < len(grid) and n not in reachable and grid[n] == EMPTY:
                reachable.add(n)
                q.append(n)

    targets: set[Cell] = set()
    opp = primary_opponent(state, me)
    rad = p.effective_bomb_radius(cfg)

    # 1. Sprawdź, czy którykolwiek żywy przeciwnik lub jego strefa ataku jest w zasięgu korytarzy gracza
    opps = alive_opponents(state, me)
    for o in opps:
        opp_c = state.player_cell(o.id)
        atk = attack_cells(state, opp_c, rad)
        opp_reachable = opp_c in reachable or any(c in reachable for c in atk)
        if opp_reachable:
            for c in atk:
                if c in reachable:
                    targets.add(c)
            for delta in (-w, w, -1, 1):
                adj = opp_c + delta
                if adj in reachable:
                    targets.add(adj)

    # 2. Jeśli przeciwnicy zablokowani lub brak celów ataku, szukaj skrzyń na granicy reachable
    if not targets:
        boxes = [i for i, v in enumerate(grid) if v == BOX]
        frontier_boxes = [b for b in boxes if any(b + delta in reachable for delta in (-w, w, -1, 1))]
        if frontier_boxes:
            if opps:
                def _min_dist_to_opps(b_cell: Cell) -> int:
                    bx, by = b_cell % w, b_cell // w
                    return min(abs(bx - state.player_cell(o.id) % w) + abs(by - state.player_cell(o.id) // w) for o in opps)
                frontier_boxes.sort(key=_min_dist_to_opps)
            for b in frontier_boxes[:4]:
                for delta in (-w, w, -1, 1):
                    adj = b + delta
                    if adj in reachable:
                        targets.add(adj)

    # 3. Dodaj osiągalne, bezpieczne itemy
    items = getattr(state, "items", None)
    if items:
        for it in items:
            it_c = getattr(it, "y", 0) * w + getattr(it, "x", 0) if hasattr(it, "x") else int(it)
            if it_c in reachable and it_c not in state.flames:
                targets.add(it_c)

    if not targets:
        targets.add(here)

    target_dist = _root_distance_map(state, targets)
    return targets, target_dist


_ACTION_PRIORITY = {
    Action.BOMB: 0,
    Action.UP: 1,
    Action.DOWN: 2,
    Action.LEFT: 3,
    Action.RIGHT: 4,
    Action.STAY: 5,
}


class MonteCarloBot(BaseBot):
    name = "montecarlo"

    def __init__(self, cfg: GameConfig, seed: int = 0, rollouts: int = 30, depth: int = 8,
                 bomb_prob: float = 0.1, *, realtime: bool = False) -> None:
        super().__init__(cfg, seed)
        if rollouts < 1 or depth < 1:
            raise ValueError("rollouts i depth muszą być dodatnie")
        self.rollouts = rollouts
        self.depth = depth
        self.bomb_prob = bomb_prob
        self.realtime = realtime
        self._default_budget = (rollouts == 30 and depth == 8)
        self._history: deque[Cell] = deque(maxlen=8)
        self._wait_count: int = 0
        self._last_action: Action = Action.STAY
        self._last_cell: Cell | None = None
        self._same_cell_count: int = 0

    def _effective_budget(self, state: GameState, n_legal: int) -> tuple[int, int]:
        """Dobiera (rollouts, depth) do trybu gry i rozmiaru mapy, by nie przeciążać CPU/RAM."""
        is_rt = self.realtime or (getattr(state, "floor", None) is not None)
        area = state.width * state.height
        if is_rt:
            eff_depth = min(self.depth, 4 if area >= 140 else 5)
            max_ops = max(48, int(13500 / max(49, area)))
            eff_rollouts = max(3, min(self.rollouts, max_ops // max(1, n_legal * eff_depth)))
            return eff_rollouts, eff_depth
        if self._default_budget and area >= 140:
            eff_depth = min(self.depth, 6)
            max_ops = max(120, int(27000 / max(81, area)))
            eff_rollouts = max(4, min(self.rollouts, max_ops // max(1, n_legal * eff_depth)))
            return eff_rollouts, eff_depth
        return self.rollouts, self.depth

    def act(self, state: GameState, me: int) -> Action:
        p = state.players[me]
        if not p.alive or p.stunned:
            set_debug(self, family="search", ops=0, detail="stunned", mode="stunned",
                      rationale="ogłuszony / martwy")
            self._last_action = Action.STAY
            return Action.STAY
        legal = legal_actions(state, me, self.cfg)
        w = state.width
        here = state.player_cell(me)
        if self._last_cell == here:
            self._same_cell_count += 1
        else:
            self._same_cell_count = 0
        self._last_cell = here

        eff_rollouts, eff_depth = self._effective_budget(state, len(legal))
        seeds = [self.rng.getrandbits(32) for _ in range(eff_rollouts)]
        values: dict[Action, float] = {}

        board_has_hazards = bool(state.bombs or state.flames)
        root_escape_step: Cell | None = None
        root_escape_plan: list[Cell] | None = None
        root_in_danger = False
        if board_has_hazards:
            from bomberman.ai.danger import escape_path
            h_root = default_horizon(self.cfg, state)
            tl_root = predict(state, h_root, self.cfg, absent=me)
            root_in_danger = in_danger(tl_root, here)
            if root_in_danger:
                root_escape_plan = escape_path(state, me, tl_root, self.cfg)
                if root_escape_plan is None:
                    root_escape_plan = escape_path(state, me, tl_root, self.cfg, best_effort=True)
                if root_escape_plan and len(root_escape_plan) >= 2:
                    root_escape_step = root_escape_plan[1]

        # Szybki filtr wstępny dla Action.BOMB:
        # 1. Sprawdzenie taktycznego sensu (bliskość wroga, skrzyni lub opcja kick)
        # 2. Filtr has_escape dla Action.BOMB w korzeniu (z uwzględnieniem piasku i lodu)
        bomb_suicide = False
        bomb_escape_path: list[Cell] | None = None
        if Action.BOMB in legal:
            if root_in_danger or not is_bomb_tactical(state, me, self.cfg):
                bomb_suicide = True
                values[Action.BOMB] = -1.0
            else:
                sim_b = state.clone()
                acts = [Action.STAY] * len(sim_b.players)
                acts[me] = Action.BOMB
                step(sim_b, acts, self.cfg, record=False)
                my_terrain = _mc_terrain(state, here)
                eff_timer = p.effective_bomb_timer(self.cfg)
                eff_rad = p.effective_bomb_radius(self.cfg)
                sand_safe = True
                if my_terrain == "s" and eff_timer < eff_rad + 2:
                    sand_safe = False

                if not sim_b.players[me].alive or not sand_safe:
                    bomb_suicide = True
                    values[Action.BOMB] = -1.0
                else:
                    from bomberman.ai.danger import escape_path
                    h_b = default_horizon(self.cfg, sim_b)
                    tl_b = predict(sim_b, h_b, self.cfg, absent=me)
                    bomb_escape_path = escape_path(sim_b, me, tl_b, self.cfg)
                    if bomb_escape_path is None:
                        bomb_suicide = True
                        values[Action.BOMB] = -1.0
                    elif my_terrain in ("s", "i") and len(bomb_escape_path) - 1 > max(2, eff_timer - 1):
                        bomb_suicide = True
                        values[Action.BOMB] = -1.0

        initial_opps = len(alive_opponents(state, me))
        initial_boxes = state.grid.count(BOX)
        initial_items = len(getattr(state, "items", []) or [])

        # Wyznaczenie osiągalnych celów
        targets, target_dist = compute_mc_targets(state, me, self.cfg)
        here_d = target_dist.get(here)

        for a in legal:
            if a == Action.BOMB and bomb_suicide:
                continue
            total = 0.0
            for s in seeds:
                total += self._rollout(state, me, a, random.Random(s), initial_opps, initial_boxes,
                                       initial_items, target_dist, eff_depth)
            v = total / eff_rollouts
            # Gdy na planszy są bomby/płomienie, zweryfikuj 1-krokowe bezpieczeństwo w korzeniu
            # (chroni szybki profil realtime o krótkim eff_depth przed wejściem w pułapkę za horyzontem)
            if board_has_hazards and a != Action.BOMB:
                sim_step = state.clone()
                step_acts = [Action.STAY] * len(sim_step.players)
                step_acts[me] = a
                step(sim_step, step_acts, self.cfg, record=False)
                if not sim_step.players[me].alive:
                    v = -1.0
                elif not has_escape(sim_step, me, self.cfg):
                    v -= 0.75
                elif root_escape_step is not None and sim_step.player_cell(me) == root_escape_step:
                    v += 0.22

            # Kara za pasywny STAY na planszy bez tykających bomb i płomieni
            if a == Action.STAY and not board_has_hazards:
                v -= 0.22
            elif a == Action.BOMB and not bomb_suicide:
                # Bonus za taktyczne postawienie bomby z potwierdzoną ucieczką
                # (kompensuje krótki horyzont depth < bomb_timer)
                v += 0.14
            elif a in DIRECTIONS:
                dx, dy = DIRECTIONS[a]
                dest = here + dy * w + dx
                if here_d is not None and dest in target_dist:
                    v += 0.055 * (here_d - target_dist[dest])
                if not board_has_hazards:
                    hist_count = self._history.count(dest)
                    v -= hist_count * 0.06
                    if self._history and dest == self._history[-1]:
                        v -= 0.07
                    if self._same_cell_count >= 2 and a == self._last_action:
                        v -= 0.25
                    elif self._same_cell_count == 0 and a == self._last_action:
                        v += 0.025
            values[a] = v

        best = max(values.values())
        candidates = [a for a in legal if values[a] >= best - 0.02]
        if len(candidates) == 1:
            action = candidates[0]
        else:
            # Deterministyczny tie-breaking z aktywnym dążeniem do celu i anty-oscylacją
            def score_candidate(a: Action) -> tuple[float, int, int, int, int]:
                val = values[a]
                if a == Action.STAY:
                    if self._wait_count >= 1 or not board_has_hazards:
                        val -= 0.06
                    return (round(val, 6), 999, 99, 0, -_ACTION_PRIORITY[a])
                if a == Action.BOMB:
                    return (round(val, 6), 0, 0, 1, -_ACTION_PRIORITY[a])
                dx, dy = DIRECTIONS[a]
                dest = here + dy * w + dx
                hist_count = self._history.count(dest)
                val -= hist_count * 0.04
                d_dest = target_dist.get(dest, 999)
                if here_d is not None and d_dest < 999:
                    if d_dest < here_d:
                        val += 0.04
                    elif d_dest > here_d:
                        val -= 0.03
                keep_dir = 1 if (self._same_cell_count == 0 and a == self._last_action) else 0
                return (round(val, 6), -d_dest, -hist_count, keep_dir, -_ACTION_PRIORITY[a])

            action = max(candidates, key=score_candidate)

        if action == Action.STAY:
            self._wait_count += 1
        else:
            self._wait_count = 0
        self._history.append(here)
        self._last_action = action

        plan = [[here % w, here // w]]
        if action == Action.BOMB and bomb_escape_path:
            plan = [[c % w, c // w] for c in bomb_escape_path[:4]]
        elif root_in_danger and root_escape_plan and len(root_escape_plan) >= 2:
            plan = [[c % w, c // w] for c in root_escape_plan[:4]]
        elif action in DIRECTIONS:
            dx, dy = DIRECTIONS[action]
            nxt = here + dy * w + dx
            plan.append([nxt % w, nxt // w])
            # Dopisz kolejny krok po mapie target_dist dla płynnego prowadzenia przez BotDriver
            if nxt in target_dist and target_dist[nxt] > 0:
                best_n2 = min(
                    (n2 for n2 in (nxt - w, nxt + w, nxt - 1, nxt + 1) if n2 in target_dist),
                    key=lambda n2: target_dist[n2],
                    default=None,
                )
                if best_n2 is not None and target_dist[best_n2] < target_dist[nxt]:
                    plan.append([best_n2 % w, best_n2 // w])

        ops = len(legal) * eff_rollouts * eff_depth
        mode_str = "escape" if root_in_danger else ("attack" if action == Action.BOMB else "montecarlo")
        set_debug(self, family="search", ops=ops,
                  detail=f"rollouts={eff_rollouts} depth={eff_depth} legal={len(legal)}",
                  mode=mode_str, plan=plan,
                  values={a.name: round(v, 3) for a, v in values.items()},
                  rationale=f"MC best={action.name} ({best:+.3f})")
        return action

    def _rollout(self, state: GameState, me: int, first: Action, rng: random.Random,
                 initial_opps: int, initial_boxes: int, initial_items: int,
                 target_dist: dict[Cell, int], depth: int | None = None) -> float:
        cfg = self.cfg
        eff_depth = depth if depth is not None else self.depth
        sim = state.clone()
        n = len(sim.players)
        actions = [Action.STAY] * n
        actions[me] = first
        hot0 = _hot_cells(sim, cfg)
        for pid in range(n):
            if pid != me:
                actions[pid] = self._policy(sim, pid, rng, hot0, None)
        step(sim, actions, cfg, record=False)
        max_threat = self._compute_threat(sim, me)

        for _ in range(eff_depth - 1):
            if sim.done:
                break
            hot = _hot_cells(sim, cfg)
            for pid in range(n):
                actions[pid] = self._policy(sim, pid, rng, hot, target_dist if pid == me else None)
            step(sim, actions, cfg, record=False)
            t = self._compute_threat(sim, me)
            if t > max_threat:
                max_threat = t
        return self._evaluate(sim, me, initial_opps, initial_boxes, initial_items, target_dist, max_threat)

    def _compute_threat(self, sim: GameState, me: int) -> float:
        """Sprawdza, czy gracz wywiera bezpośrednie zagrożenie na żywego przeciwnika."""
        if not sim.players[me].alive or not sim.bombs:
            return 0.0
        w = sim.width
        opps = [o for o in sim.players if o.id != me and o.alive]
        if not opps:
            return 0.0
        opp_cells = {sim.player_cell(o.id) for o in opps}
        for b in sim.bombs:
            if b.owner != me:
                continue
            bx, by = int(b.x + 0.5), int(b.y + 0.5)
            b_cell = by * w + bx
            for delta in (-w, w, -1, 1):
                c = b_cell
                for _ in range(b.radius):
                    c += delta
                    if not (0 <= c < len(sim.grid)):
                        break
                    v = sim.grid[c]
                    if v == WALL or v == BOX:
                        break
                    if c in opp_cells:
                        return 0.35
        return 0.0

    def _policy(self, sim: GameState, pid: int, rng: random.Random, hot: set[Cell],
                target_dist: dict[Cell, int] | None) -> Action:
        """Celowa i bezpieczna polityka symulacji z taktycznym stawianiem bomb."""
        p = sim.players[pid]
        if not p.alive or p.vx or p.vy:
            return Action.STAY
        legal = legal_actions(sim, pid, self.cfg)
        w = sim.width
        here = int(p.y + 0.5) * w + int(p.x + 0.5)

        # Taktyczne stawianie bomb w symulacji
        if Action.BOMB in legal and is_bomb_tactical(sim, pid, self.cfg):
            if rng.random() < (0.45 if target_dist is not None else 0.30):
                sim_test = sim.clone()
                acts = [Action.STAY] * len(sim_test.players)
                acts[pid] = Action.BOMB
                step(sim_test, acts, self.cfg, record=False)
                if sim_test.players[pid].alive and has_escape(sim_test, pid, self.cfg):
                    return Action.BOMB

        safe: list[Action] = []
        weights: list[float] = []
        here_d = target_dist.get(here, 999) if target_dist is not None else 999

        for a in legal:
            if a == Action.BOMB:
                continue
            n = here
            if a != Action.STAY:
                dx, dy = DIRECTIONS[a]
                n = here + dy * w + dx
                b_adj = bomb_at(sim, n) if sim.bombs else None
                if b_adj is not None:
                    in_flight = getattr(b_adj, "flight", None) is not None
                    if not (p.has_kick(self.cfg) and not b_adj.moving and not in_flight):
                        n = here
            if n not in hot:
                safe.append(a)
                if target_dist is None:
                    weights.append(0.5 if a == Action.STAY else 1.5)
                else:
                    n_d = target_dist.get(n, 999)
                    if a == Action.STAY:
                        weights.append(0.15 if not hot else 2.0)
                    elif n_d < here_d:
                        weights.append(8.0)
                    elif n_d == here_d:
                        weights.append(1.2)
                    else:
                        weights.append(0.15)

        if safe:
            return rng.choices(safe, weights=weights, k=1)[0]
        return rng.choice(legal)

    def _evaluate(self, sim: GameState, me: int, initial_opps: int, initial_boxes: int,
                  initial_items: int, target_dist: dict[Cell, int], max_threat: float) -> float:
        mine = sim.players[me].alive
        opps = alive_opponents(sim, me)
        if not mine:
            return 0.0 if not opps else -1.0
        if not opps or sim.winner == me:
            return 1.0

        w = sim.width
        my_cell = sim.player_cell(me)

        # 1. Sprawdzenie zagrożenia gracza na liściu rolloutu (+ pułapka bez ucieczki przy małym depth)
        danger_penalty = 0.0
        in_threat_zone = my_cell in sim.flames
        if not in_threat_zone and sim.bombs:
            mx, my = my_cell % w, my_cell // w
            for b in sim.bombs:
                bx, by = int(b.x + 0.5), int(b.y + 0.5)
                if (bx == mx and abs(by - my) <= b.radius) or (by == my and abs(bx - mx) <= b.radius):
                    in_threat_zone = True
                    break

        if sim.bombs or in_threat_zone:
            h = default_horizon(self.cfg, sim)
            tl = predict(sim, h, self.cfg, absent=me)
            trapped = not has_escape(sim, me, self.cfg, horizon=h, timeline=tl)
            if trapped and (in_threat_zone or in_danger(tl, my_cell) or any(b.owner == me for b in sim.bombs)):
                danger_penalty = 0.85
            elif in_threat_zone and in_danger(tl, my_cell):
                danger_penalty = 0.20

        # Dodatkowa kara na piasku i lodzie, jeśli gracz jest w strefie zagrożenia
        terr = _mc_terrain(sim, my_cell)
        if terr in ("s", "i") and danger_penalty > 0:
            danger_penalty += 0.10

        # 2. Sygnał eliminacji rywali
        new_dead_opps = max(0, initial_opps - len(opps))
        kills_signal = new_dead_opps / max(1, initial_opps)

        # 3. Zniszczone skrzynie + skrzynie objęte tykającymi bombami gracza (gdy ma ucieczkę)
        destroyed_boxes = max(0, initial_boxes - sim.grid.count(BOX))
        pending_boxes = 0
        has_own_bomb = False
        if danger_penalty < 0.5 and sim.bombs:
            hit_boxes: set[Cell] = set()
            for b in sim.bombs:
                if b.owner != me:
                    continue
                has_own_bomb = True
                b_cell = int(b.y + 0.5) * w + int(b.x + 0.5)
                for delta in (-w, w, -1, 1):
                    c = b_cell
                    for _ in range(b.radius):
                        c += delta
                        if not (0 <= c < len(sim.grid)):
                            break
                        v = sim.grid[c]
                        if v == WALL:
                            break
                        if v == BOX:
                            hit_boxes.add(c)
                            break
            pending_boxes = len(hit_boxes)
        box_score = 0.06 * min(4, destroyed_boxes) + 0.04 * min(3, pending_boxes)

        # 4. Zdobyte nagrody ze state.items
        current_items = len(getattr(sim, "items", []) or [])
        collected_items = max(0, initial_items - current_items)
        item_score = 0.15 * min(3, collected_items)

        # 5. Dystans do celów i przeciwnika
        d_target = target_dist.get(my_cell)
        if d_target is not None:
            # Jeśli czekamy na wybuch własnej bezpiecznej bomby, nie karz za bezpieczny dystans 1-2 pól
            eff_d = max(0, d_target - 2) if (has_own_bomb and danger_penalty == 0.0) else d_target
            norm_dist = min(1.0, eff_d / (sim.width + sim.height))
        else:
            min_opp_dist = min(
                abs(my_cell % w - sim.player_cell(e.id) % w) + abs(my_cell // w - sim.player_cell(e.id) // w)
                for e in opps
            )
            norm_dist = min(1.0, min_opp_dist / (sim.width + sim.height))

        # Waga dystansu: aktywna presja zarówno w 1v1 jak i FFA
        w_dist = 0.32 if sim.tick > 90 or len(opps) == 1 else 0.28

        score = (
            0.50
            + 0.42 * kills_signal
            + max_threat
            + box_score
            + item_score
            - 1.0 * danger_penalty
            - w_dist * norm_dist
        )
        return score


def _hot_cells(sim: GameState, cfg: GameConfig) -> set[Cell]:
    """Pola, w które polityka symulacji nie wchodzi: zasięg bomb bliskich wybuchu i trwający ogień."""
    floor = getattr(sim, "floor", None)
    lookahead = POLICY_LOOKAHEAD + (1 if floor is not None else 0)
    cells = _blast_cells(sim, lookahead)
    if cfg.flame_duration > 1:
        cells.update(c for c, left in sim.flames.items() if left > 1)
    w = sim.width
    for b in sim.bombs:
        if b.moving or getattr(b, "moved", False):
            bx, by = int(b.x + 0.5), int(b.y + 0.5)
            cells.add(by * w + bx)
    return cells


def _blast_cells(sim: GameState, max_timer: int | None) -> set[Cell]:
    """Krzyże wybuchów bomb (bez reakcji łańcuchowych), opcjonalnie tylko z zapalnikiem <= max_timer."""
    w = sim.width
    grid = sim.grid
    cells: set[Cell] = set()
    for b in sim.bombs:
        if max_timer is not None and b.timer > max_timer:
            continue
        center = int(b.y + 0.5) * w + int(b.x + 0.5)
        cells.add(center)
        for delta in (-w, w, -1, 1):
            c = center
            for _ in range(b.radius):
                c += delta
                if c < 0 or c >= len(grid):
                    break
                v = grid[c]
                if v == WALL:
                    break
                cells.add(c)
                if v == BOX:
                    break
    return cells


def _mobility(sim: GameState, cell: Cell) -> int:
    w = sim.width
    return sum(1 for n in (cell - w, cell + w, cell - 1, cell + 1)
               if sim.grid[n] == EMPTY and (not sim.bombs or bomb_at(sim, n) is None))
