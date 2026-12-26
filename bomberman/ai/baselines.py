"""Boty bazowe do porównań."""

from __future__ import annotations

from collections import deque

from bomberman.ai.base import BaseBot
from bomberman.ai.danger import (
    compute_contested_cells,
    danger_ticks,
    default_horizon,
    escape_path,
    in_danger,
    predict,
)
from bomberman.ai.features import _blast_cells, bomb_has_escape, bomb_is_useful
from bomberman.ai.telemetry import set_debug
from bomberman.engine.rules import bomb_at, legal_actions, obstacle_at, step
from bomberman.engine.state import (
    BOX,
    DIR4,
    DIRECTIONS,
    EMPTY,
    MOVES,
    WALL,
    Action,
    Bomb,
    Cell,
    GameState,
)


def _blast_cross(state: GameState, b: Bomb) -> set[Cell]:
    """Pola krzyża wybuchu bomby b z uwzględnieniem ścian i skrzyń (raycasting po siatce)."""
    w = state.width
    bx, by = int(b.x + 0.5), int(b.y + 0.5)
    center = by * w + bx
    cells = {center}
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        c = center
        for _ in range(b.radius):
            c += dy * w + dx
            if state.grid[c] == WALL:
                break
            cells.add(c)
            if state.grid[c] == BOX:
                break
    return cells


def _cell_terrain(state: GameState, cell: Cell) -> str:
    """Zwraca kod podłoża pola: 'g' (trawa), 'i' (lód), 's' (piasek)."""
    floor = getattr(state, "floor", None)
    if floor is not None and 0 <= cell < len(floor):
        return floor[cell]
    return "g"


def _sliding_bomb_hazard(state: GameState) -> set[Cell]:
    """Pola, przez które przemieści się ślizgająca się bomba do zatrzymania."""
    w = state.width
    hazard: set[Cell] = set()
    for b in state.bombs:
        if abs(b.vx) > 1e-4 or abs(b.vy) > 1e-4:
            dx = 1 if b.vx > 0 else (-1 if b.vx < 0 else 0)
            dy = 1 if b.vy > 0 else (-1 if b.vy < 0 else 0)
            c = int(b.y + 0.5) * w + int(b.x + 0.5)
            hazard.add(c)
            for _ in range(8):
                nxt = c + dy * w + dx
                if state.grid[nxt] == WALL or (state.obstacles and obstacle_at(state, nxt)):
                    break
                hazard.add(nxt)
                if state.grid[nxt] == BOX or bomb_at(state, nxt) is not None:
                    break
                c = nxt
    return hazard


class RandomBot(BaseBot):
    """Losowa legalna akcja."""

    name = "random"

    def act(self, state: GameState, me: int) -> Action:
        legal = legal_actions(state, me, self.cfg)
        action = self.rng.choice(legal)
        set_debug(self, family="random", ops=1, detail="uniform", mode="random",
                  rationale=f"losowo → {action.name}")
        return action


class RandomSafeBot(BaseBot):
    """Kompletny, zoptymalizowany algorytm RandomSafe: stochastyczny baseline z twardym filtrem bezpieczeństwa.

    1. Twardy filtr bezpieczeństwa (Hard Safety Filter):
       - Bezwarunkowe odrzucenie samobójstw, wejścia w ogień i pod ślizgające się bomby.
       - Faza ewakuacji: gdy bot stoi w ogniu, na bombie lub w krzyżu rażenia własnej bomby,
         natychmiast wykonuje bezpieczne kopnięcie lub krok escape_path().
       - Zabezpieczenie przed rykoszetem przy kopaniu bomb (sprawdzenie obecności ściany).
       - Łączna ucieczka dla wielobombowości (max_bombs > 1) – nowa bomba nie może uwięzić bota.
       - Podłoża: zapas timera na piasku (timer >= radius + 2) oraz zakaz wbiegania na lód w stronę ognia.

    2. Motywacja taktyczna i stochastyczny wybór (Heuristic Weighted Choice):
       - Zintegrowany BFS wyznaczający najbliższe skrzynie (odblokowywanie mapy), wrogów i nagrody.
       - Anty-oscylacja: bufor historii ostatnich 6 pól (deque) eliminujący zapętlenia tam i z powrotem.
       - Ważenie bezpiecznych akcji według celów gry i losowanie: self.rng.choices(candidates, weights).
    """

    name = "randomsafe"

    def __init__(self, cfg: GameConfig, seed: int = 0) -> None:
        super().__init__(cfg, seed)
        self._history: deque[Cell] = deque(maxlen=6)
        self._last_cell: Cell | None = None
        self._last_action: Action = Action.STAY
        self._same_cell_count: int = 0

    def act(self, state: GameState, me: int) -> Action:
        p = state.players[me]
        if not p.alive or p.stunned:
            set_debug(self, family="random", ops=0, detail="stunned", mode="stunned",
                      rationale="ogłuszony / brak akcji")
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

        horizon = default_horizon(self.cfg, state)
        contested = compute_contested_cells(state, me, None, self.cfg)
        timeline = predict(state, horizon, self.cfg, absent=me)
        dt = danger_ticks(timeline)
        my_terrain = _cell_terrain(state, here)

        # 1. Sprawdzenie zagrożenia ze strony własnej bomby lub ślizgającej się bomby
        own_bombs = [b for b in state.bombs if b.owner == me]
        sliding_hazard = _sliding_bomb_hazard(state)
        in_sliding_hazard = here in sliding_hazard
        on_own_bomb = any(int(b.x + 0.5) == here % w and int(b.y + 0.5) == here // w for b in own_bombs)

        # 2. Faza ewakuacji przed własną bombą (lub odsunięcia jej kopnięciem)
        if own_bombs:
            own_sim = state.clone()
            own_sim.bombs = [b for b in own_sim.bombs if b.owner == me]
            own_tl = predict(own_sim, horizon, self.cfg, absent=me)
            if in_danger(own_tl, here) or on_own_bomb or in_sliding_hazard:
                # (a) Defensywne kopnięcie własnej bomby odsuwające zagrożenie
                if p.has_kick(self.cfg):
                    for a in MOVES:
                        if a in legal:
                            dx, dy = DIRECTIONS[a]
                            tc = here + dy * w + dx
                            b_target = bomb_at(state, tc)
                            if b_target is not None and b_target.owner == me and not (b_target.vx or b_target.vy):
                                fc = tc + dy * w + dx
                                # Ochrona przed rykoszetem od ściany
                                if 0 <= fc < len(state.grid) and state.grid[fc] == EMPTY and bomb_at(state, fc) is None:
                                    sim_k = state.clone()
                                    acts = [Action.STAY] * len(sim_k.players)
                                    acts[me] = a
                                    step(sim_k, acts, self.cfg, record=False)
                                    if sim_k.players[me].alive:
                                        self._history.append(here)
                                        self._last_action = a
                                        set_debug(self, family="random", ops=len(legal), detail="kick_escape",
                                                  mode="escape",
                                                  plan=[[here % w, here // w], [tc % w, tc // w]],
                                                  rationale=f"defensywne kopnięcie własnej bomby [{my_terrain}] → {a.name}")
                                        return a

                # (b) BFS ścieżki ucieczki przed własną bombą (escape_path)
                esc = escape_path(own_sim, me, own_tl, self.cfg)
                if esc and len(esc) >= 2:
                    next_c = esc[1]
                    delta = next_c - here
                    esc_act = {-w: Action.UP, w: Action.DOWN, -1: Action.LEFT, 1: Action.RIGHT}.get(delta)
                    if esc_act in legal:
                        self._history.append(here)
                        self._last_action = esc_act
                        plan = [[c % w, c // w] for c in esc]
                        set_debug(self, family="random", ops=len(legal), detail=f"escape_len={len(esc)}",
                                  mode="escape", plan=plan,
                                  rationale=f"ucieczka przed własną bombą ({len(esc)-1} kroków, [{my_terrain}]) → {esc_act.name}")
                        return esc_act

                # (c) Best-effort survival (gdy brak pełnej ucieczki)
                esc_be = escape_path(own_sim, me, own_tl, self.cfg, best_effort=True)
                if esc_be and len(esc_be) >= 2:
                    delta = esc_be[1] - here
                    be_act = {-w: Action.UP, w: Action.DOWN, -1: Action.LEFT, 1: Action.RIGHT}.get(delta)
                    if be_act in legal:
                        self._history.append(here)
                        self._last_action = be_act
                        plan = [[c % w, c // w] for c in esc_be]
                        set_debug(self, family="random", ops=len(legal), detail="best_effort",
                                  mode="survive", plan=plan,
                                  rationale=f"ratunek przed własną bombą → {be_act.name}")
                        return be_act

        # 3. Zintegrowany BFS: analiza osiągalnych pól, skrzyń, wrogów i nagród
        dist: dict[Cell, int] = {here: 0}
        first_step: dict[Cell, Action] = {}
        queue = deque([here])
        while queue:
            c = queue.popleft()
            d = dist[c]
            for dx, dy in DIR4:
                nxt = c + dy * w + dx
                if not (0 <= nxt < len(state.grid)) or nxt in dist or state.grid[nxt] != EMPTY:
                    continue
                if bomb_at(state, nxt) is not None:
                    continue
                if state.obstacles and obstacle_at(state, nxt):
                    continue
                dist[nxt] = d + 1
                first_step[nxt] = first_step[c] if c != here else {-w: Action.UP, w: Action.DOWN, -1: Action.LEFT, 1: Action.RIGHT}[dy * w + dx]
                queue.append(nxt)

        # Skrzynie do wysadzenia
        closest_box_step: Action | None = None
        min_box_dist = 999
        for c, d in dist.items():
            if d >= min_box_dist:
                continue
            for dx, dy in DIR4:
                nc = c + dy * w + dx
                if 0 <= nc < len(state.grid) and state.grid[nc] == BOX:
                    min_box_dist = d
                    closest_box_step = first_step.get(c)
                    break

        # Wrogowie
        closest_enemy_step: Action | None = None
        min_enemy_dist = 999
        for opp in state.players:
            if opp.id != me and opp.alive:
                e_cell = state.player_cell(opp.id)
                e_dist = dist.get(e_cell)
                if e_dist is not None and e_dist < min_enemy_dist:
                    min_enemy_dist = e_dist
                    closest_enemy_step = first_step.get(e_cell)

        # Gdy wróg jest za skrzyniami i brak bezpośredniego dojścia, kieruj się w stronę wroga
        if closest_enemy_step is None:
            best_manh = 999
            for opp in state.players:
                if opp.id != me and opp.alive:
                    ox, oy = state.xy(state.player_cell(opp.id))
                    for c in dist:
                        if c == here:
                            continue
                        cx, cy = state.xy(c)
                        m_dist = abs(cx - ox) + abs(cy - oy)
                        if m_dist < best_manh and c in first_step:
                            best_manh = m_dist
                            closest_enemy_step = first_step[c]

        # Nagrody (items)
        closest_item_step: Action | None = None
        min_item_dist = 999
        items = getattr(state, "items", None)
        if items:
            for it in items:
                it_c = getattr(it, "y", 0) * w + getattr(it, "x", 0) if hasattr(it, "x") else int(it)
                if it_c in dist and dist[it_c] < min_item_dist:
                    if it_c not in state.flames and dt.get(it_c, 99) > dist[it_c] + 1:
                        min_item_dist = dist[it_c]
                        closest_item_step = first_step.get(it_c)

        # 4. Sprawdzenie ofensywnego kopnięcia bomby
        kick_action: Action | None = None
        if p.has_kick(self.cfg):
            for a in MOVES:
                if a in legal:
                    dx, dy = DIRECTIONS[a]
                    target_c = here + dy * w + dx
                    b_target = bomb_at(state, target_c)
                    if b_target is not None and not (b_target.vx or b_target.vy):
                        front_c = target_c + dy * w + dx
                        # Sprawdź, czy pole przed bombą jest wolne (brak rykoszetu)
                        if 0 <= front_c < len(state.grid) and state.grid[front_c] == EMPTY and bomb_at(state, front_c) is None:
                            c_slide = front_c
                            reaches_target = False
                            for _ in range(7):
                                nxt_slide = c_slide + dy * w + dx
                                if not (0 <= nxt_slide < len(state.grid)) or state.grid[nxt_slide] == WALL:
                                    break
                                if state.grid[nxt_slide] == BOX:
                                    reaches_target = True
                                    break
                                c_slide = nxt_slide
                                for opp in state.players:
                                    if opp.id != me and opp.alive:
                                        if state.player_cell(opp.id) in _blast_cells(state, c_slide, b_target.radius):
                                            reaches_target = True
                                            break
                                if reaches_target:
                                    break
                            if reaches_target:
                                sim_k = state.clone()
                                acts = [Action.STAY] * len(sim_k.players)
                                acts[me] = a
                                step(sim_k, acts, self.cfg, record=False)
                                if sim_k.players[me].alive:
                                    sim_tl = predict(sim_k, horizon, self.cfg, absent=me)
                                    if escape_path(sim_k, me, sim_tl, self.cfg) is not None:
                                        kick_action = a
                                        break

        # 5. Generowanie wag bezpiecznych akcji (Faza 2)
        candidates: list[Action] = []
        weights: list[float] = []

        eff_radius = p.effective_bomb_radius(self.cfg)
        eff_timer = p.effective_bomb_timer(self.cfg)

        # (a) BOMB:
        if Action.BOMB in legal:
            # Uwzględnienie podłoża: na piasku wymagany większy zapas timera
            sand_safe = True
            if my_terrain == "s" and eff_timer < eff_radius + 2:
                sand_safe = False

            if sand_safe and bomb_has_escape(state, me, self.cfg):
                blast = _blast_cells(state, here, eff_radius)
                box_count = sum(1 for c in blast if state.grid[c] == BOX)
                enemy_near = any(state.player_cell(opp.id) in blast for opp in state.players if opp.id != me and opp.alive)
                if box_count > 0 or enemy_near:
                    bomb_weight = 1.0 + box_count * 1.0
                    if enemy_near:
                        bomb_weight += 2.5
                    candidates.append(Action.BOMB)
                    weights.append(bomb_weight)

        # (b) MOVES (UP, DOWN, LEFT, RIGHT, STAY):
        own_bombs = [b for b in state.bombs if b.owner == me]
        own_urgent: set[Cell] = set()
        for b in own_bombs:
            own_urgent.update(_blast_cross(state, b))

        for a in legal:
            if a == Action.BOMB:
                continue

            # 1-krokowa symulacja przeżycia
            sim = state.clone()
            acts = [Action.STAY] * len(sim.players)
            acts[me] = a
            step(sim, acts, self.cfg, record=False)
            if not sim.players[me].alive:
                continue

            nxt_cell = sim.player_cell(me)

            # Zakaz wejścia w aktywny ogień, pod ślizgającą się bombę lub we własny wybuch
            if nxt_cell in state.flames or nxt_cell in sliding_hazard:
                continue

            # Pełna ochrona przed własną bombą: nie wracaj w jej krzyż ani w ślepy zaułek
            if own_bombs:
                own_sim = sim.clone()
                own_sim.bombs = [b for b in own_sim.bombs if b.owner == me]
                own_tl = predict(own_sim, horizon, self.cfg, absent=me)
                if in_danger(own_tl, nxt_cell) or escape_path(own_sim, me, own_tl, self.cfg) is None:
                    continue

            # Lód i piasek: ostrożność, by nie wjeżdżać w strefę rychłego wybuchu
            nxt_terr = _cell_terrain(state, nxt_cell)
            if nxt_terr == "i" and (dt.get(nxt_cell, 99) <= 2):
                continue
            if nxt_terr == "s" and (dt.get(nxt_cell, 99) <= 1):
                continue

            # Podstawa wagi dla bezpiecznego ruchu
            w_score = 2.0

            # Bonusy taktyczne
            if a == kick_action:
                w_score += 5.0
            if closest_item_step is not None and a == closest_item_step:
                w_score += 4.5
            if closest_box_step is not None and a == closest_box_step:
                w_score += 2.5
            if closest_enemy_step is not None and a == closest_enemy_step:
                w_score += 2.5

            # Anty-oscylacja: kara za pola obecne w historii ostatnich kroków (wzmocniona przy pętli >= 3)
            hist_cnt = self._history.count(nxt_cell)
            recent_penalty = hist_cnt * (1.8 if hist_cnt >= 3 else 1.2)
            w_score -= recent_penalty

            # Anti-stuck przy utknięciu na tym samym polu
            if self._same_cell_count >= 2:
                if a == self._last_action and a in MOVES:
                    w_score *= 0.05
                elif a in MOVES:
                    w_score += 3.0

            if a == Action.STAY:
                # Oczekiwanie za rogiem ma sens tylko gdy na planszy leży nasza tykająca bomba
                has_own_bomb = any(b.owner == me for b in state.bombs)
                w_score = 2.5 if has_own_bomb else 0.2

            w_score = max(0.05, w_score)
            candidates.append(a)
            weights.append(w_score)

        # 6. Wybór akcji z rozkładu ważonego
        if candidates:
            # Gdy bot utknął (>= 2 decyzje bez zmiany pola), wymuś deterministycznie najlepszą alternatywę
            if self._same_cell_count >= 2:
                move_indices = [i for i, a in enumerate(candidates) if a in MOVES and a != self._last_action]
                if move_indices:
                    best_i = max(move_indices, key=lambda i: weights[i])
                    action = candidates[best_i]
                else:
                    action = self.rng.choices(candidates, weights=weights)[0]
            else:
                action = self.rng.choices(candidates, weights=weights)[0]
        else:
            action = self.rng.choice(legal)

        self._history.append(here)
        self._last_action = action
        plan = [[here % w, here // w]]
        if action in DIRECTIONS:
            dx, dy = DIRECTIONS[action]
            plan.append([here % w + dx, here // w + dy])
        mode_str = "attack" if action == Action.BOMB else ("kick" if action == kick_action else "randomsafe")
        set_debug(self, family="random", ops=len(legal), detail=f"safe_pool={len(candidates)}/{len(legal)}",
                  mode=mode_str, plan=plan,
                  rationale=f"taktyczny bezpieczny ruch [{my_terrain}] ({len(candidates)} opcji) → {action.name}")
        return action
