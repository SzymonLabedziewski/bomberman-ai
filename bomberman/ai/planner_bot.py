"""Bot A: planowanie bezpiecznych ścieżek z uwzględnieniem czasu wybuchów.

Każdy tick:
1. Predykcja zagrożeń (`predict`) na H ticków do przodu.
2. Jeśli pole bota będzie w ogniu, bot idzie najkrótszą ścieżką ucieczki (BFS po stanach (pole, tick)).
   Najpierw szuka ucieczki omijającej pola sporne (te, na które przeciwnik może dojść nie później niż bot).
3. W przeciwnym razie ocenia ataki (położenie bomby, kopnięcia) w hipotetycznym stanie. Atak jest
   dozwolony tylko wtedy, gdy bot ma pewną drogę ucieczki, także gdy przeciwnik w tym samym ticku
   położy bombę albo kopnie którąś z bomb, do których zdąży dojść (`with_kick_threats`). Najwyżej oceniana jest pułapka (przeciwnik zagrożony i bez ucieczki), potem
   zagrożenie przeciwnika, tym wyżej, im mniejszy bezpieczny obszar mu zostaje, a na końcu
   niszczenie skrzyń.
4. W pozostałych przypadkach podchodzi do przeciwnika (albo do skrzyń), wybierając tylko ruchy,
   po których istnieje droga ucieczki.
"""

from __future__ import annotations

from collections import deque

from bomberman.ai.base import BaseBot
from bomberman.ai.opponents import primary_opponent, primary_opponent_id
from bomberman.ai.danger import (
    TickInfo,
    compute_contested_cells,
    danger_ticks,
    default_horizon,
    escape_path,
    in_danger,
    opponent_reach,
    predict,
    with_kick_threats,
)
from bomberman.ai.features import _blast_cells, _can_setup_kick_attack, attack_cells, box_neighbours
from bomberman.ai.telemetry import set_debug
from bomberman.config import GameConfig
from bomberman.engine.rules import bomb_at, legal_actions, obstacle_at, step
from bomberman.engine.state import BOX, DIRECTIONS, EMPTY, MOVES, WALL, Action, Cell, GameState

TRAP_SCORE = 100.0
THREAT_SCORE = 10.0
AREA_SCORE = 20.0
AREA_NORM = 20
MIN_ATTACK_SCORE = 1.0

# Tryb czasu rzeczywistego: zapas (w tickach) między dotarciem w bezpieczne miejsce a wybuchem,
# wymagany przy decyzji o ataku. Lód (bezwładność) i piasek (wolniejszy chód) dostają większy zapas.
RT_ATTACK_MARGIN = {"g": 0, "i": 1, "s": 1}
# Na trawie ogień chwilę "trwa" w snapshotach, więc jako krok potrzeba 1 ticka, na piasku dłużej,
# gdy zapalnik nie został już przeskalowany przez most realtime (bot sam stoi na piasku).
RT_SAND_STEP_COST = 2
# Ile pól planu ucieczki przekazujemy sterownikowi po postawieniu bomby (BotDriver czyta ten atrybut).
RT_ESCAPE_STEPS = 8


def _planner_terrain(state: GameState, cell: Cell) -> str:
    floor = getattr(state, "floor", None)
    if floor is not None and 0 <= cell < len(floor):
        return floor[cell]
    return "g"


class PlannerBot(BaseBot):
    name = "planner"
    rt_escape_steps = RT_ESCAPE_STEPS

    def __init__(self, cfg: GameConfig, seed: int = 0, horizon: int | None = None) -> None:
        super().__init__(cfg, seed)
        self.horizon = horizon or default_horizon(cfg)
        self._history: deque[Cell] = deque(maxlen=6)
        self._wait_count: int = 0
        self._last_action: Action = Action.STAY
        self._plan: list[Cell] = []
        self._rt: dict | None = None
        self._step_cost = None

    def act(self, state: GameState, me: int) -> Action:
        self._ops = 0
        # Most realtime ustawia `state.rt`; w trybie klasycznym jest None i wszystkie gałęzie RT są pomijane.
        self._rt = getattr(state, "rt", None)
        self._step_cost = self._rt_step_cost(state) if self._rt is not None else None
        p = state.players[me]
        if not p.alive or p.stunned:
            set_debug(self, family="search", ops=0, detail="stunned", mode="stunned",
                      rationale="ogłuszony / martwy")
            self._last_action = Action.STAY
            return Action.STAY
        legal = legal_actions(state, me, self.cfg)
        h = max(self.horizon, default_horizon(self.cfg, state))
        timeline = predict(state, h, self.cfg, absent=me)
        here = state.player_cell(me)
        w = state.width
        enemies = [e for e in state.players if e.id != me and e.alive]
        if not enemies:
            if in_danger(timeline, here):
                path = self._escape(state, me, timeline, best_effort=True)
                chosen = self._follow(state, path or [here], "survive", legal)
                self._last_action = chosen
                return chosen
            self._last_action = Action.STAY
            return Action.STAY

        reach = self._opponent_reach(state, me)
        cautious = with_kick_threats(state, me, timeline, self.cfg, reach)
        immediate_contested = {c: d for c, d in reach.items() if d <= 1}

        chosen: Action | None = None
        if self._rt is not None and in_danger(timeline, here):
            chosen = self._rt_evacuate(state, me, timeline, cautious, reach, immediate_contested, legal, h)
        elif in_danger(timeline, here):
            chosen = self._defensive_kick(state, me, legal, h)
            if chosen is None:
                attempts = []
                if cautious is not timeline:
                    attempts += [(cautious, reach), (cautious, immediate_contested), (cautious, None)]
                attempts += [(timeline, reach), (timeline, immediate_contested), (timeline, None)]
                for tl, contested in attempts:
                    path = self._escape(state, me, tl, contested=contested)
                    if path is not None:
                        # Jeśli pierwszy krok wchodzi na pole bezpośrednio sporne (d==1), a my mamy wyższe ID
                        # i możemy bezpiecznie przeczekać 1 tick na obecnym polu, uniknij zderzenia w drzwiach.
                        if (contested is None and len(path) >= 2 and path[1] != here
                                and reach.get(path[1], 99) <= 1):
                            fire_t1 = tl[1].flames if len(tl) > 1 else set()
                            comp_ids = [
                                e.id for e in enemies
                                if abs(state.player_cell(e.id) % w - path[1] % w)
                                + abs(state.player_cell(e.id) // w - path[1] // w) == 1
                            ]
                            if comp_ids and me > min(comp_ids) and here not in fire_t1:
                                delayed = self._escape(state, me, tl, start=here, start_t=1)
                                if delayed is not None:
                                    path = [here] + delayed
                        chosen = self._follow(state, path, "escape", legal)
                        break
                if chosen is None:
                    # Ostateczność: best_effort wyłącznie na prawdziwych bombach (nie na cautious kick)
                    path = self._escape(state, me, timeline, contested=None, best_effort=True)
                    chosen = self._follow(state, path or [here], "survive", legal)
        else:
            attack = self._best_attack(state, me, legal)
            if attack is not None:
                chosen = attack
            else:
                if cautious is not timeline:
                    action = self._approach(state, me, cautious, legal)
                    if self.debug.get("mode") != "wait":
                        chosen = action
                if chosen is None:
                    chosen = self._approach(state, me, timeline, legal)

        if chosen == Action.STAY:
            self._wait_count += 1
        else:
            self._wait_count = 0
        self._history.append(here)
        self._last_action = chosen
        return chosen

    def _defensive_kick(self, state: GameState, me: int, legal: list[Action], h: int) -> Action | None:
        """Kopnięcie sąsiedniej bomby, które od razu oczyszcza nasze pole i zostawia ucieczkę."""
        p = state.players[me]
        if not p.has_kick(self.cfg):
            return None
        w = state.width
        here = state.player_cell(me)
        for a in MOVES:
            if a not in legal:
                continue
            dx, dy = DIRECTIONS[a]
            adj = here + dy * w + dx
            if bomb_at(state, adj) is None:
                continue
            sim_k = state.clone()
            actions = [Action.STAY] * len(sim_k.players)
            actions[me] = a
            step(sim_k, actions, self.cfg, record=False)
            if not sim_k.players[me].alive:
                continue
            sub_tl = predict(sim_k, h, self.cfg, absent=me)
            new_here = sim_k.player_cell(me)
            if in_danger(sub_tl, new_here):
                continue
            esc_k = self._escape(sim_k, me, sub_tl)
            if esc_k is not None:
                self._plan = [here] + esc_k
                plan = [[c % w, c // w] for c in self._plan]
                set_debug(self, family="search", ops=self._ops,
                          detail=f"bfs_nodes={self._ops}", mode="escape",
                          plan=plan, rationale=f"defensywne kopnięcie bomby → {a.name}")
                return a
        return None

    # --- tryb czasu rzeczywistego ---

    def _rt_evacuate(self, state: GameState, me: int, timeline: list[TickInfo],
                     cautious: list[TickInfo], reach: dict[Cell, int],
                     immediate_contested: dict[Cell, int], legal: list[Action], h: int) -> Action:
        """Ucieczka w realtime: od najostrożniejszej osi czasu do optymistycznej, potem dotychczasowy plan.

        Snapshot zaokrągla zapalniki w dół (rzeczywisty wybuch nastąpi do 1 ticka później), więc gdy
        pesymistyczna oś czasu nie daje ucieczki, sprawdzamy oś z zapalnikami +1, zanim uznamy sytuację
        za beznadziejną. Ucieczka "best effort" stojąca w krzyżu ognia to ostateczność.
        """
        kick = self._defensive_kick(state, me, legal, h)
        if kick is not None:
            return kick
        attempts: list[tuple[list[TickInfo], dict[Cell, int] | None]] = []
        if cautious is not timeline:
            attempts += [(cautious, reach), (cautious, immediate_contested)]
        attempts += [(timeline, reach), (timeline, immediate_contested), (timeline, None)]
        for tl, contested in attempts:
            path = self._escape(state, me, tl, contested=contested)
            if path is not None:
                return self._follow(state, path, "escape", legal)

        optimistic = self._optimistic_timeline(state, me, h)
        path = self._escape(state, me, optimistic)
        if path is not None:
            return self._follow(state, path, "escape", legal)

        committed = self._committed_step(state, me, timeline)
        if committed is not None:
            return self._follow(state, committed, "escape", legal)

        path = self._escape(state, me, optimistic, best_effort=True)
        return self._follow(state, path or [state.player_cell(me)], "survive", legal)

    def _optimistic_timeline(self, state: GameState, me: int, h: int) -> list[TickInfo]:
        sim = state.clone()
        for b in sim.bombs:
            b.timer += 1
        return predict(sim, h + 1, self.cfg, absent=me)

    def _committed_step(self, state: GameState, me: int, timeline: list[TickInfo]) -> list[Cell] | None:
        """Reszta poprzedniego planu (np. ucieczki zaplanowanej przy stawianiu bomby), jeśli jest nadal przechodnia."""
        here = state.player_cell(me)
        if here not in self._plan:
            return None
        rest = self._plan[self._plan.index(here):]
        if len(rest) < 2 or rest[1] == here:
            return None
        fire_next = timeline[1].flames if len(timeline) > 1 else set()
        if not self._walkable(state, rest[1], me) or rest[1] in fire_next:
            return None
        return rest

    def _rt_new_bomb_timers(self, before: GameState, sim: GameState) -> None:
        """Bomby postawione w hipotezie dostają zapalnik, jaki pokaże pierwszy snapshot po postawieniu."""
        fuse = int(self._rt.get("new_bomb_fuse", 0)) if self._rt else 0
        if fuse <= 0:
            return
        old = {b.id for b in before.bombs}
        for b in sim.bombs:
            if b.id not in old:
                b.timer = min(b.timer, fuse)

    def _rt_step_cost(self, state: GameState):
        """Koszt kroku na piasku, gdy most realtime nie przeskalował już zapalnika (bot stoi poza piaskiem)."""
        floor = state.floor
        if self._rt is None or floor is None or float(self._rt.get("speed_ratio", 1.0)) < 1.0:
            return None
        if "s" not in floor:
            return None
        return lambda c: RT_SAND_STEP_COST if floor[c] == "s" else 1

    # --- predykcja i ucieczka ---

    def _escape(self, state: GameState, me: int, timeline: list[TickInfo], start: Cell | None = None,
                start_t: int = 0, contested: dict[Cell, int] | None = None,
                best_effort: bool = False, margin: int = 0) -> list[Cell] | None:
        bfs_stats: dict = {}
        path = escape_path(state, me, timeline, self.cfg, start=start, start_t=start_t,
                           contested=contested, best_effort=best_effort, stats=bfs_stats,
                           step_cost=self._step_cost, fire_margin=margin)
        self._ops += int(bfs_stats.get("nodes", 0))
        return path

    def _opponent_reach(self, state: GameState, me: int, start: Cell | None = None) -> dict[Cell, int]:
        """Najwcześniejszy tick, w którym przeciwnik może stanąć na danym polu."""
        return opponent_reach(state, me, self.horizon, start=start)

    def _follow(self, state: GameState, path: list[Cell], mode: str, legal: list[Action]) -> Action:
        w = state.width
        self._plan = list(path)
        plan = [[c % w, c // w] for c in path]
        set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                  mode=mode, plan=plan, rationale=f"Planner: {mode}, ścieżka {len(path)} pól")
        if len(path) < 2 or path[1] == path[0]:
            return Action.STAY
        action = _direction(path[0], path[1], w)
        return action if action in legal else Action.STAY

    def _hypothetical(self, state: GameState, me: int, mine: Action,
                      theirs: Action, opp_id: int | None = None) -> GameState:
        sim = state.clone()
        actions = [Action.STAY] * len(sim.players)
        actions[me] = mine
        if opp_id is None:
            opp = self._find_primary_opponent(state, me)
            opp_id = opp.id if opp is not None else None
        if opp_id is not None and opp_id < len(sim.players) and sim.players[opp_id].alive:
            actions[opp_id] = theirs
        step(sim, actions, self.cfg, record=False)
        if self._rt is not None:
            self._rt_new_bomb_timers(state, sim)
        return sim

    # --- atak ---

    def _find_primary_opponent(self, state: GameState, me: int) -> Player | None:
        """Wybiera cel: najbliższy osiągalny korytarzowo przeciwnik (zamiast prostego Manhattanu)."""
        enemies = [p for p in state.players if p.id != me and p.alive]
        if not enemies:
            return None
        here = state.player_cell(me)
        reach = self._distances_to(state, me, {here})
        w = state.width
        hx, hy = here % w, here // w

        best_opp: Player | None = None
        best_cost = 10**9

        for opp in enemies:
            opp_cell = state.player_cell(opp.id)
            ox, oy = opp_cell % w, opp_cell // w
            manh = abs(ox - hx) + abs(oy - hy)
            d = reach.get(opp_cell)
            cost = d if d is not None else (100 + manh)
            if cost < best_cost:
                best_cost = cost
                best_opp = opp
        return best_opp

    def _best_attack(self, state: GameState, me: int, legal: list[Action]) -> Action | None:
        cfg = self.cfg
        w = state.width
        enemies = [p for p in state.players if p.id != me and p.alive]
        if not enemies:
            return None
        here = state.player_cell(me)
        p_me = state.players[me]

        rt = self._rt is not None
        candidates: list[Action] = []
        if rt:
            # Jedna własna bomba naraz: kolejna dopiero po wybuchu poprzedniej
            if Action.BOMB in legal and not any(b.owner == me for b in state.bombs):
                candidates.append(Action.BOMB)
        elif Action.BOMB in legal:
            # Uwzględnienie podłoża na piasku (wymagany zapas ucieczki)
            my_terrain = _planner_terrain(state, here)
            eff_timer = p_me.effective_bomb_timer(cfg)
            eff_rad = p_me.effective_bomb_radius(cfg)
            sand_safe = True
            if my_terrain == "s" and eff_timer < eff_rad + 2:
                sand_safe = False

            if sand_safe:
                candidates.append(Action.BOMB)

        # Taktyczne kopanie bomb (has_kick)
        if p_me.has_kick(cfg):
            for a in MOVES:
                if a in legal:
                    dx, dy = DIRECTIONS[a]
                    adj = here + dy * w + dx
                    if bomb_at(state, adj) is not None:
                        candidates.append(a)

        if not candidates:
            return None

        best_score, best_action, best_path = 0.0, None, None

        for a in candidates:
            sim = self._hypothetical(state, me, a, Action.STAY)
            if not sim.players[me].alive:
                continue

            h = max(self.horizon, default_horizon(cfg, sim))
            timeline = predict(sim, h, self.cfg, absent=me)
            reach = self._opponent_reach(sim, me)
            contested = {c: max(0, t - 1) for c, t in reach.items()}
            cautious = with_kick_threats(sim, me, timeline, self.cfg, contested)

            # Sprawdź drogę ucieczki (w realtime z zapasem: T_ucieczki + M(teren) <= T_zapalnika)
            margin = RT_ATTACK_MARGIN.get(_planner_terrain(state, here), 1) if rt else 0
            mine = self._escape(sim, me, cautious, contested=contested, margin=margin)
            if mine is None:
                continue
            if not rt and a == Action.BOMB and _planner_terrain(state, here) in ("s", "i"):
                eff_t = p_me.effective_bomb_timer(cfg)
                if len(mine) - 1 > max(2, eff_t - 1):
                    continue

            # Sprawdź obronę przed natychmiastową kontrbombą ze strony przeciwników w pobliżu
            counter_safe = True
            for opp in enemies:
                if Action.BOMB in legal_actions(state, opp.id, cfg):
                    opp_cell = state.player_cell(opp.id)
                    ox, oy = state.xy(opp_cell)
                    hx, hy = state.xy(here)
                    max_r = max(cfg.bomb_radius, p_me.effective_bomb_radius(cfg), opp.effective_bomb_radius(cfg))
                    if abs(ox - hx) + abs(oy - hy) <= max_r + 2:
                        if not self._survives_counter_bomb(state, me, a, opp.id):
                            counter_safe = False
                            break
            if not counter_safe:
                continue

            score = 0.0
            # Ocena przeciwko wszystkim żywym przeciwnikom
            for opp in enemies:
                opp_sim = sim.players[opp.id]
                if not opp_sim.alive:
                    score += TRAP_SCORE * 2
                elif in_danger(timeline, sim.player_cell(opp.id)):
                    area: set[Cell] = set()
                    escape_path(sim, opp.id, timeline, self.cfg, collect=area)
                    if not area:
                        score += TRAP_SCORE
                    else:
                        score += THREAT_SCORE + AREA_SCORE * max(0.0, 1.0 - len(area) / AREA_NORM)
            threat_score = score

            # Taktyczna ocena kopnięcia bomby (z uwzględnieniem poślizgu na lodzie do 15 pól)
            if a in MOVES and p_me.has_kick(cfg):
                for opp in enemies:
                    opp_c = state.player_cell(opp.id)
                    ox, oy = state.xy(opp_c)
                    for b in sim.bombs:
                        if b.moving or b.moved:
                            bx, by = int(b.x + 0.5), int(b.y + 0.5)
                            dist_to_opp = abs(bx - ox) + abs(by - oy)
                            if dist_to_opp <= b.radius:
                                score += THREAT_SCORE * 0.8
                            elif dist_to_opp <= b.radius + 3:
                                score += THREAT_SCORE * 0.4

            if a == Action.BOMB:
                boxes = _boxes_in_blast(sim, here, p_me.effective_bomb_radius(cfg))
                # W realtime bomba musi coś dać: skrzynię albo realne zagrożenie przeciwnika
                if rt and boxes == 0 and threat_score <= 0.0:
                    continue
                opp_reachable = any(self._reachable(state, me, state.player_cell(e.id)) for e in enemies)
                score += boxes * (0.8 if opp_reachable else 1.5)

                # Inicjacja Plant-and-Kick
                if p_me.has_kick(cfg) and _can_setup_kick_attack(state, me, cfg):
                    score += 3.0

                # Odcięcie korytarza (zoning) jeśli przeciwnik jest blisko w linii prostej
                if opp_reachable:
                    for opp in enemies:
                        opp_c = state.player_cell(opp.id)
                        ox, oy = state.xy(opp_c)
                        hx, hy = state.xy(here)
                        manh = abs(ox - hx) + abs(oy - hy)
                        if (ox == hx or oy == hy) and manh <= p_me.effective_bomb_radius(cfg) + 1:
                            dx = 0 if ox == hx else (1 if ox > hx else -1)
                            dy = 0 if oy == hy else (1 if oy > hy else -1)
                            clear = True
                            cur = here
                            for _ in range(manh):
                                cur += dy * w + dx
                                if cur == opp_c:
                                    break
                                if state.grid[cur] != EMPTY:
                                    clear = False
                                    break
                            if clear:
                                score += 2.0

            if score > best_score:
                best_score, best_action, best_path = score, a, mine

        min_score = 0.3 if state.tick > 130 or self._wait_count >= 2 else MIN_ATTACK_SCORE
        if best_action is None or best_score < min_score:
            return None

        self._plan = list(best_path)
        plan = [[c % w, c // w] for c in best_path]
        set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                  mode="attack", plan=plan,
                  rationale=f"atak score={best_score:.1f}")
        self.debug["score"] = round(best_score, 1)
        return best_action

    def _survives_counter_bomb(self, state: GameState, me: int, mine: Action, opp_id: int) -> bool:
        """Czy bot nadal ma ucieczkę, jeśli przeciwnik opp_id w tym samym ticku położy bombę."""
        sim = self._hypothetical(state, me, mine, Action.BOMB, opp_id=opp_id)
        if not sim.players[me].alive:
            return False
        h = max(self.horizon, default_horizon(self.cfg, sim))
        timeline = predict(sim, h, self.cfg, absent=me)
        reach = self._opponent_reach(sim, me)
        cautious = with_kick_threats(sim, me, timeline, self.cfg, reach)
        bound = 2 if mine == Action.BOMB else 1
        imm_contested = {c: max(0, d - (1 if mine == Action.BOMB else 0)) for c, d in reach.items() if d <= bound}
        return self._escape(sim, me, cautious, contested=imm_contested or None) is not None

    def _trace_approach_steps(self, state: GameState, me: int, start: Cell,
                              dist: dict[Cell, int], max_steps: int = 3) -> list[Cell]:
        """Dopisuje kolejne kroki po mapie odległości `dist`, by BotDriver miał wielokrokowy plan."""
        w = state.width
        res = [start]
        cur = start
        cur_d = dist.get(cur)
        if cur_d is None or cur_d <= 0:
            return res
        for _ in range(max_steps):
            best_n = None
            best_d = cur_d
            for n in (cur - w, cur + w, cur - 1, cur + 1):
                nd = dist.get(n)
                if nd is not None and nd < best_d and self._walkable(state, n, me):
                    best_d = nd
                    best_n = n
            if best_n is None:
                break
            res.append(best_n)
            cur = best_n
            cur_d = best_d
            if cur_d <= 0:
                break
        return res

    # --- podchodzenie ---

    def _approach(self, state: GameState, me: int, timeline: list[TickInfo], legal: list[Action]) -> Action:
        cfg = self.cfg
        w = state.width
        here = state.player_cell(me)
        enemies = [p for p in state.players if p.id != me and p.alive]
        if not enemies:
            return Action.STAY

        p_me = state.players[me]
        primary_opp = self._find_primary_opponent(state, me)
        opp_reach = self._opponent_reach(state, me)

        # Cele podejścia:
        # 1. Bezpieczne nagrody (power-upy) leżące blisko gracza
        item_targets: set[Cell] = set()
        items = getattr(state, "items", None)
        if items:
            for it in items:
                it_c = getattr(it, "y", 0) * w + getattr(it, "x", 0) if hasattr(it, "x") else int(it)
                if self._walkable(state, it_c, me) and not in_danger(timeline, it_c):
                    item_targets.add(it_c)

        # 2. Pola ataku najbliższego żywego wroga
        targets: set[Cell] = set()
        if primary_opp is not None:
            radius = p_me.effective_bomb_radius(cfg)
            targets = attack_cells(state, state.player_cell(primary_opp.id), radius)

        dist = self._distances_to(state, me, targets) if targets else {}

        # Jeśli są osiągalne itemy i są w miarę blisko (<= 6 kroków), rozważ zbieranie
        if item_targets:
            item_dist = self._distances_to(state, me, item_targets)
            if here in item_dist and item_dist[here] <= 6:
                if here not in dist or item_dist[here] < dist[here]:
                    dist = item_dist

        # Jeśli nie ma ścieżki do pól ataku wroga: spróbuj do skrzyń
        boxes = box_neighbours(state)
        if here not in dist and boxes:
            # Strategiczny wybór skrzyń otwierających drogę do wroga
            if primary_opp is not None:
                ox, oy = state.xy(state.player_cell(primary_opp.id))
                reach = self._distances_to(state, me, {here})
                reachable_boxes = [b for b in boxes if b in reach]
                if reachable_boxes:
                    best_boxes = sorted(reachable_boxes, key=lambda b: abs(b % w - ox) + abs(b // w - oy))[:4]
                    dist = self._distances_to(state, me, set(best_boxes))
            if here not in dist:
                dist = self._distances_to(state, me, boxes)

        # Na mapach otwartych (brak skrzyń lub niedostępne) idź wprost w stronę najbliższego wroga (zoning)
        if here not in dist and primary_opp is not None:
            ox, oy = state.xy(state.player_cell(primary_opp.id))
            reach = self._distances_to(state, me, {here})
            if reach:
                closest = min(reach, key=lambda c: abs(c % w - ox) + abs(c // w - oy))
                dist = self._distances_to(state, me, {closest})

        inf = float("inf")
        here_dist = dist.get(here, inf)
        last_dir = DIRECTIONS.get(self._last_action)

        raw_options: list[tuple[float, float, Action, Cell, float]] = []
        for a in legal:
            if a == Action.BOMB:
                continue
            n = here
            hysteresis = 0.0
            if a != Action.STAY:
                dx, dy = DIRECTIONS[a]
                n = here + dy * w + dx
                if bomb_at(state, n) is not None:
                    continue
                if last_dir is not None:
                    if (dx, dy) == (-last_dir[0], -last_dir[1]):
                        hysteresis = 1.2
                    elif (dx, dy) == last_dir:
                        hysteresis = -0.15
            raw_d = dist.get(n, inf)
            hist_penalty = self._history.count(n) * 1.5
            raw_options.append((raw_d + hist_penalty + hysteresis, self.rng.random(), a, n, raw_d))
        raw_options.sort()

        fire_next = timeline[1].flames if len(timeline) > 1 else set()
        first_fire = danger_ticks(timeline) if self._rt is not None else {}
        free_direct: list[tuple[float, Action, Cell, list[Cell]]] = []
        free_flank: list[tuple[float, Action, Cell, list[Cell]]] = []
        free_stay: list[tuple[float, Action, Cell, list[Cell]]] = []
        contested: list[tuple[float, Action, Cell, list[Cell]]] = []

        for sort_k, _, a, n, raw_d in raw_options:
            if n in fire_next:
                continue
            if first_fire and n != here:
                # Lód (bezwładność) i piasek (wolny chód): nie wchodź na pole, które zaraz zapłonie
                t_fire = first_fire.get(n)
                terr = _planner_terrain(state, n)
                if t_fire is not None and ((terr == "i" and t_fire <= 2) or (terr == "s" and t_fire <= 1)):
                    continue
            path = self._escape(state, me, timeline, start=n, start_t=1, contested=opp_reach)
            if path is None:
                continue

            counter_safe = True
            for opp in enemies:
                if Action.BOMB in legal_actions(state, opp.id, cfg):
                    ox, oy = state.xy(state.player_cell(opp.id))
                    max_r = max(cfg.bomb_radius, p_me.effective_bomb_radius(cfg), opp.effective_bomb_radius(cfg))
                    if abs(n % w - ox) + abs(n // w - oy) <= max_r + 2:
                        if not self._survives_counter_bomb(state, me, a, opp.id):
                            counter_safe = False
                            break
            if not counter_safe:
                continue

            entry = (sort_k, a, n, path)
            if a == Action.STAY:
                free_stay.append(entry)
            elif opp_reach.get(n, inf) <= 1:
                contested.append(entry)
            elif raw_d < here_dist:
                free_direct.append(entry)
            elif raw_d <= here_dist + 1 and raw_d != inf:
                free_flank.append(entry)

        chosen: tuple[float, Action, Cell, list[Cell]] | None = None
        mode = "approach"
        rationale = "podejście z bezpieczną ucieczką"
        if free_direct:
            chosen = free_direct[0]
        elif contested and self._wait_count < 2:
            # Punkt 2: Seat Yield dla N graczy (współzawodnictwo o pole n)
            d, a, n, path = contested[0]
            competitors = [
                e.id for e in enemies
                if abs(state.xy(state.player_cell(e.id))[0] - state.xy(n)[0]) +
                   abs(state.xy(state.player_cell(e.id))[1] - state.xy(n)[1]) <= 2
            ]
            yield_move = False
            if competitors:
                comp = min(competitors)
                if state.tick % 2 == 0:
                    yield_move = me > comp
                else:
                    yield_move = me < comp
            else:
                yield_move = (state.tick + me) % 2 == 0

            if yield_move:
                self._plan = [here]
                set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                          mode="yield", rationale="ustępuję spornego pola (seat yield)")
                return Action.STAY
            chosen = contested[0]
            rationale = "podejście na sporne pole"
        elif free_flank and (self._wait_count >= 1 or not free_stay):
            chosen = free_flank[0]
            mode = "flank"
            rationale = "ruch flankujący (przełamanie impasu)"
        elif free_stay:
            chosen = free_stay[0]
            mode = "wait"
            rationale = "brak lepszego ruchu — czekam"
        elif free_flank:
            chosen = free_flank[0]
            mode = "flank"
            rationale = "wymuszony ruch boczny"

        if chosen is not None:
            _, a, n, path = chosen
            if len(path) == 1 and n != here and n in dist:
                path = self._trace_approach_steps(state, me, n, dist, max_steps=3)
            self._plan = [here] + path if (not path or path[0] != here) else list(path)
            plan = [[c % w, c // w] for c in self._plan]
            set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                      mode=mode, plan=plan, rationale=rationale)
            return a

        self._plan = [here]
        set_debug(self, family="search", ops=self._ops, detail=f"bfs_nodes={self._ops}",
                  mode="wait", rationale="brak bezpiecznego ruchu — czekam")
        return Action.STAY

    def _walkable(self, state: GameState, cell: Cell, me: int) -> bool:
        if state.grid[cell] != EMPTY or bomb_at(state, cell) is not None:
            return False
        if state.obstacles and obstacle_at(state, cell):
            return False
        for opp in state.players:
            if opp.id != me and opp.alive and state.player_cell(opp.id) == cell:
                return False
        return True

    def _distances_to(self, state: GameState, me: int, sources: set[Cell]) -> dict[Cell, int]:
        """Odległości (w ruchach) od zbioru pól docelowych, liczone po polach przechodnich."""
        w = state.width
        here = state.player_cell(me)
        dist = {}
        queue = deque()
        for s in sources:
            if s == here or self._walkable(state, s, me):
                dist[s] = 0
                queue.append(s)
        while queue:
            c = queue.popleft()
            d = dist[c]
            for n in (c - w, c + w, c - 1, c + 1):
                if n not in dist and (n == here or self._walkable(state, n, me)):
                    dist[n] = d + 1
                    queue.append(n)
        return dist

    def _reachable(self, state: GameState, me: int, target: Cell) -> bool:
        w = state.width
        neighbours = {target - w, target + w, target - 1, target + 1}
        return state.player_cell(me) in self._distances_to(state, me, neighbours)


def _direction(a: Cell, b: Cell, w: int) -> Action:
    d = b - a
    if d == -w:
        return Action.UP
    if d == w:
        return Action.DOWN
    if d == -1:
        return Action.LEFT
    if d == 1:
        return Action.RIGHT
    return Action.STAY


def _boxes_in_blast(state: GameState, center: Cell, radius: int) -> int:
    w = state.width
    count = 0
    for delta in (-w, w, -1, 1):
        c = center
        for _ in range(radius):
            c += delta
            v = state.grid[c]
            if v == WALL:
                break
            if v == BOX:
                count += 1
                break
    return count
