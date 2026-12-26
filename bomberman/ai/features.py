"""Dyskretyzacja stanu gry do klucza tablicy Q (z cechami kierunkowymi ucieczki i nawigacji)."""

from __future__ import annotations

from collections import deque

from bomberman.ai.danger import (
    TickInfo,
    compute_contested_cells,
    danger_ticks,
    default_horizon,
    escape_path,
    has_escape,
    in_danger,
    opponent_reach,
    predict,
    with_kick_threats,
)
from bomberman.ai.opponents import primary_opponent_id
from bomberman.config import GameConfig
from bomberman.engine.rules import bomb_at, legal_actions, obstacle_at, step
from bomberman.engine.state import BOX, DIR4, DIRECTIONS, EMPTY, MOVES, WALL, Action, Cell, GameState


def _stay(state: GameState) -> list[Action]:
    return [Action.STAY] * len(state.players)


def _opp_id(state: GameState, me: int) -> int | None:
    return primary_opponent_id(state, me)


def _me_can_kick(state: GameState, me: int, cfg: GameConfig) -> bool:
    """Kopanie przez flagę globalną lub power-up gracza."""
    return bool(state.players[me].alive and state.players[me].has_kick(cfg))


def _any_can_kick(state: GameState, cfg: GameConfig) -> bool:
    return any(p.alive and p.has_kick(cfg) for p in state.players)


_ACTION_CODE = {
    Action.UP: 1,
    Action.DOWN: 2,
    Action.LEFT: 3,
    Action.RIGHT: 4,
    Action.STAY: 5,
}


def _bucket_eta(eta: int | None) -> int:
    """0 = brak ognia, 1 = za 1–2 ticki, 2 = za 3–5, 3 = później."""
    if eta is None:
        return 0
    if eta <= 2:
        return 1
    if eta <= 5:
        return 2
    return 3


def _blast_cells(state: GameState, center: Cell, radius: int) -> set[Cell]:
    """Pola krzyża wybuchu od `center` (jak w silniku: ściana/skrzynia kończy promień)."""
    w = state.width
    cells = {center}
    for dx, dy in DIR4:
        c = center
        for _ in range(radius):
            c = c + dy * w + dx
            if state.grid[c] == WALL:
                break
            cells.add(c)
            if state.grid[c] == BOX:
                break
    return cells


def bomb_has_escape(state: GameState, me: int, cfg: GameConfig) -> bool:
    """Czy po położeniu bomby teraz (przeciwnicy STAY) istnieje ucieczka."""
    if Action.BOMB not in legal_actions(state, me, cfg):
        return False
    sim = state.clone()
    actions = _stay(sim)
    actions[me] = Action.BOMB
    step(sim, actions, cfg, record=False)
    if not sim.players[me].alive:
        return False
    horizon = default_horizon(cfg, sim)
    tl = predict(sim, horizon, cfg, absent=me)
    reach = opponent_reach(sim, me, horizon)
    if reach:
        contested = {c: max(0, t - 1) for c, t in reach.items()}
        cautious = with_kick_threats(sim, me, tl, cfg, contested)
        if escape_path(sim, me, cautious, cfg, contested=contested) is not None:
            return True
    return escape_path(sim, me, tl, cfg) is not None


def bomb_is_useful(state: GameState, me: int, cfg: GameConfig,
                   *, escape_checked: bool | None = None) -> bool:
    """Czy bomba ma sens taktyczny: niszczy skrzynie albo realnie grozi przeciwnikowi.

    Na pustej mapie, gdy przeciwnik jest daleko / ma ucieczkę, zwraca False —
    blokuje spam „postaw i schowaj się”.
    """
    if Action.BOMB not in legal_actions(state, me, cfg):
        return False
    if escape_checked is False:
        return False
    if escape_checked is None and not bomb_has_escape(state, me, cfg):
        return False

    here = state.player_cell(me)
    blast = _blast_cells(state, here, cfg.bomb_radius)
    boxes = sum(1 for c in blast if state.grid[c] == BOX)
    if boxes > 0:
        return True

    if _me_can_kick(state, me, cfg) and _can_setup_kick_attack(state, me, cfg):
        return True

    opp = _opp_id(state, me)
    if opp is None or not state.players[opp].alive:
        return False

    opp_cell = state.player_cell(opp)
    if opp_cell in blast:
        return True

    ax, ay = state.players[me].cell
    bx, by = state.players[opp].cell
    manh = abs(ax - bx) + abs(ay - by)
    max_reach = (cfg.physics.knock_range + 1) if cfg.physics.knockback else (cfg.bomb_radius + 3)
    if manh > max(max_reach, cfg.bomb_radius + 3):
        return False

    sim = state.clone()
    actions = _stay(sim)
    actions[me] = Action.BOMB
    step(sim, actions, cfg, record=False)
    if not sim.players[opp].alive:
        return True
    horizon = default_horizon(cfg)
    tl = predict(sim, horizon, cfg, absent=me)
    if opp_cell in danger_ticks(tl) or (sim.players[opp].alive and not has_escape(sim, opp, cfg, timeline=tl)):
        return True
    # Odrzut (knockback): bomba w linii otwartego korytarza ogłuszy / odepchnie przeciwnika lub inną bombę
    if cfg.physics.knockback:
        for info in tl[1:]:
            if opp_cell in info.knocks:
                return True
    same_row = ay == by
    same_col = ax == bx
    if (same_row or same_col) and manh <= cfg.bomb_radius + 2:
        return True
    return False


def _can_setup_kick_attack(state: GameState, me: int, cfg: GameConfig) -> bool:
    """Czy położenie bomby na `here` pozwala cofnąć się o 1 pole i kopnąć ją w realny cel (wroga lub skrzynię)."""
    if not _me_can_kick(state, me, cfg):
        return False
    w = state.width
    here = state.player_cell(me)
    opp = _opp_id(state, me)
    opp_alive = opp is not None and state.players[opp].alive
    opp_cell = state.player_cell(opp) if opp_alive else -1

    for a in MOVES:
        dx, dy = DIRECTIONS[a]
        # Pole za nami (na które cofniemy się po postawieniu bomby, by ją kopnąć w kierunku `a`)
        back = here - dy * w - dx
        # Pole przed nami (w kierunku kopnięcia `a` musi być puste, by bomba ruszyła)
        front = here + dy * w + dx
        if state.grid[back] != EMPTY or bomb_at(state, back) is not None:
            continue
        if state.obstacles and obstacle_at(state, back):
            continue
        if opp_alive and opp_cell == back:
            continue
        if state.grid[front] != EMPTY or bomb_at(state, front) is not None:
            continue
        if state.obstacles and obstacle_at(state, front):
            continue

        # Skanujemy korytarz w kierunku kopnięcia (do 7 pól zasięgu ślizgu)
        c = here
        hits_target = False
        for step_d in range(1, 8):
            nxt_c = c + dy * w + dx
            if state.grid[nxt_c] == WALL or (state.obstacles and obstacle_at(state, nxt_c)):
                break
            if state.grid[nxt_c] == BOX:
                if step_d >= cfg.bomb_radius:
                    hits_target = True
                break
            c = nxt_c
            if opp_alive and step_d >= 2:
                # Krzyż wybuchu z pola `c` (z uwzględnieniem ścian i filarów!) sięga wroga
                if opp_cell in _blast_cells(state, c, cfg.bomb_radius):
                    hits_target = True
                    break
        if hits_target:
            return True
    return False


def kick_score(state: GameState, me: int, action: Action, cfg: GameConfig) -> float:
    """Ocena taktyczna kopnięcia bomby ruchem `action` (> 0 oznacza bezpieczne i celowe kopnięcie)."""
    if not _me_can_kick(state, me, cfg) or action not in MOVES:
        return 0.0
    legal = legal_actions(state, me, cfg)
    if action not in legal:
        return 0.0
    w = state.width
    here = state.player_cell(me)
    dx, dy = DIRECTIONS[action]
    target_cell = here + dy * w + dx
    b = bomb_at(state, target_cell)
    if b is None or b.vx or b.vy:
        return 0.0

    sim = state.clone()
    actions = _stay(sim)
    actions[me] = action
    step(sim, actions, cfg, record=False)
    if not sim.players[me].alive:
        return 0.0
    horizon = default_horizon(cfg)
    tl = predict(sim, horizon, cfg, absent=me)
    if escape_path(sim, me, tl, cfg) is None:
        return 0.0

    # Sprawdź, czy bomba faktycznie przesunęła się o co najmniej 1 pole po kopnięciu
    kb = next((x for x in sim.bombs if x.id == b.id), None)
    bx, by = int(b.x + 0.5), int(b.y + 0.5)
    if kb is not None and not (kb.vx or kb.vy):
        if int(kb.x + 0.5) == bx and int(kb.y + 0.5) == by:
            return 0.0

    # Oś czasu bez kopnięcia (do porównania, czy kopnięcie daje zysk względem zostawienia bomby)
    passive_tl = predict(state, horizon, cfg, absent=me)

    score = 0.0
    opp = _opp_id(state, me)
    opp_alive = opp is not None and state.players[opp].alive
    if opp_alive:
        if not sim.players[opp].alive:
            return 100.0
        opp_cell = sim.player_cell(opp)
        if not has_escape(sim, opp, cfg, timeline=tl):
            score += 80.0
        elif in_danger(tl, opp_cell) and not in_danger(passive_tl, opp_cell):
            score += 45.0
        if cfg.physics.knockback and any(opp_cell in info.knocks for info in tl[1:]):
            score += 30.0
        ox, oy = state.players[opp].cell
        before_dist = abs(bx - ox) + abs(by - oy)
        # Sprawdź minimalny dystans ślizgającej się bomby do wroga
        if kb is not None:
            end_x, end_y = int(kb.x + 0.5), int(kb.y + 0.5)
        else:
            end_x, end_y = bx + dx, by + dy
        after_dist = abs(end_x - ox) + abs(end_y - oy)
        if after_dist < before_dist and (after_dist <= cfg.bomb_radius + 1 or end_x == ox or end_y == oy):
            score += 18.0

    # Obronne kopnięcie: tylko gdy to bomba wroga / pchnięta bomba, albo bez kopnięcia nie mieliśmy ucieczki!
    if not in_danger(tl, sim.player_cell(me)):
        if b.owner != me or b.moved or escape_path(state, me, passive_tl, cfg) is None:
            score += 35.0

    # Niszczenie skrzyń na końcu ślizgu bomby (tylko gdy kopnięta bomba niszczy więcej niż niekopnięta)
    if tl and passive_tl:
        boxes_passive_left = sum(1 for v in passive_tl[-1].grid if v == BOX)
        boxes_kicked_left = sum(1 for v in tl[-1].grid if v == BOX)
        if boxes_kicked_left < boxes_passive_left:
            score += 15.0 * (boxes_passive_left - boxes_kicked_left)

    return score


def kick_is_useful(state: GameState, me: int, action: Action, cfg: GameConfig) -> bool:
    """Czy ruch `action` kopie bombę w sposób bezpieczny dla `me` i taktycznie korzystny."""
    return kick_score(state, me, action, cfg) > 0.0


def best_kick_action(state: GameState, me: int, cfg: GameConfig) -> Action | None:
    """Zwraca najlepszy ruch kopiący sąsiednią bombę (lub None, jeśli brak użytecznego kopnięcia)."""
    if not _me_can_kick(state, me, cfg) or not state.bombs or not state.players[me].alive:
        return None
    best_a: Action | None = None
    best_s = 0.0
    for a in MOVES:
        s = kick_score(state, me, a, cfg)
        if s > best_s:
            best_s = s
            best_a = a
    return best_a


def _step_to_action(src: Cell, nxt: Cell, w: int) -> Action:
    d = nxt - src
    if d == -w:
        return Action.UP
    if d == w:
        return Action.DOWN
    if d == -1:
        return Action.LEFT
    if d == 1:
        return Action.RIGHT
    return Action.STAY


_OPPOSITE_MOVE = {
    Action.UP: Action.DOWN,
    Action.DOWN: Action.UP,
    Action.LEFT: Action.RIGHT,
    Action.RIGHT: Action.LEFT,
}


def best_escape_action(state: GameState, me: int, cfg: GameConfig,
                       timeline: list[TickInfo] | None = None,
                       cautious: list[TickInfo] | None = None,
                       reach: dict[Cell, int] | None = None) -> Action | None:
    """Zwraca pierwszy ruch na najkrótszej ścieżce ucieczki z zagrożenia (lub None gdy bezpiecznie).

    Przy możliwości kopania bomb (`has_kick`), gdy gracz stoi na świeżo położonej bombie,
    preferuje bezpieczny krok w tył, który ustawia gracza do natychmiastowego kopnięcia bomby
    w kolejnym ticku.
    """
    if not state.players[me].alive:
        return None
    horizon = default_horizon(cfg)
    if timeline is None:
        if not state.bombs and not state.flames:
            return None
        timeline = predict(state, horizon, cfg, absent=me)
    here = state.player_cell(me)
    if reach is None:
        reach = opponent_reach(state, me, horizon)
    if cautious is None:
        cautious = with_kick_threats(state, me, timeline, cfg, reach)

    # Jeśli gracz stoi na bombie i może się cofnąć tak, by w kolejnym ticku kopnąć ją w cel — wybierz ten krok
    if _me_can_kick(state, me, cfg) and bomb_at(state, here) is not None:
        legal = legal_actions(state, me, cfg)
        best_setup_act: Action | None = None
        best_setup_score = 0.0
        for a in MOVES:
            if a not in legal:
                continue
            sim = state.clone()
            acts = _stay(sim)
            acts[me] = a
            step(sim, acts, cfg, record=False)
            if not sim.players[me].alive:
                continue
            kick_dir = _OPPOSITE_MOVE[a]
            ks = kick_score(sim, me, kick_dir, cfg)
            if ks > best_setup_score:
                best_setup_score = ks
                best_setup_act = a
        if best_setup_act is not None:
            return best_setup_act

    in_knock = cfg.physics.knockback and any(here in info.knocks for info in cautious[1:])
    if not in_danger(cautious, here) and not in_danger(timeline, here) and not in_knock:
        return None

    attempts = [(cautious, reach), (cautious, None)] if cautious is not timeline else []
    attempts += [(timeline, reach), (timeline, None)]
    path = None
    for tl, contested in attempts:
        path = escape_path(state, me, tl, cfg, contested=contested)
        if path is not None:
            break
    if path is None:
        path = escape_path(state, me, timeline, cfg, best_effort=True)
    if not path or len(path) < 2:
        return Action.STAY
    return _step_to_action(path[0], path[1], state.width)


def dir_safety_mask(state: GameState, me: int, cfg: GameConfig,
                    timeline: list[TickInfo] | None = None,
                    cautious: list[TickInfo] | None = None) -> str:
    """4-znakowy kod bezpieczeństwa dla (UP, DOWN, LEFT, RIGHT):
    '0' = nielegalny / pewna śmierć / brak ucieczki,
    '1' = w zasięgu ognia lub odrzutu (knockback), ale z drogą ucieczki,
    '2' = w pełni bezpieczne pole poza promieniem wybuchu i odrzutu (lub bezpieczne kopnięcie bomby).
    """
    if not state.players[me].alive:
        return "0000"
    legal = set(legal_actions(state, me, cfg))
    w = state.width
    here = state.player_cell(me)
    horizon = default_horizon(cfg)
    bombs_out = bool(state.bombs or state.flames or (
        cfg.physics.moving_obstacles and state.obstacles))
    if bombs_out and timeline is None:
        timeline = predict(state, horizon, cfg, absent=me)
    if cautious is None:
        cautious = timeline
        if timeline is not None and _any_can_kick(state, cfg) and state.bombs:
            reach = opponent_reach(state, me, horizon)
            cautious = with_kick_threats(state, me, timeline, cfg, reach)

    fire_next = cautious[1].flames if (cautious and len(cautious) > 1) else set()
    chars: list[str] = []
    for a in MOVES:
        if a not in legal:
            chars.append("0")
            continue
        dx, dy = DIRECTIONS[a]
        n = here + dy * w + dx
        if bomb_at(state, n) is not None:
            if not _me_can_kick(state, me, cfg):
                chars.append("0")
                continue
            ks = kick_score(state, me, a, cfg)
            if ks > 0.0:
                chars.append("2")
                continue
            sim = state.clone()
            acts = _stay(sim)
            acts[me] = a
            step(sim, acts, cfg, record=False)
            if not sim.players[me].alive:
                chars.append("0")
                continue
            sim_tl = predict(sim, horizon, cfg, absent=me)
            if escape_path(sim, me, sim_tl, cfg) is None:
                chars.append("0")
            elif in_danger(sim_tl, sim.player_cell(me)):
                chars.append("1")
            else:
                chars.append("2")
            continue

        if not bombs_out or cautious is None:
            chars.append("2")
            continue
        if n in fire_next:
            chars.append("0")
            continue
        esc = escape_path(state, me, cautious, cfg, start=n, start_t=1)
        if esc is None and cautious is not timeline and timeline is not None:
            esc = escape_path(state, me, timeline, cfg, start=n, start_t=1)
        if esc is None:
            chars.append("0")
        elif in_danger(cautious, n) or (cfg.physics.knockback and any(n in info.knocks for info in cautious[1:])):
            chars.append("1")
        else:
            chars.append("2")
    return "".join(chars)


def attack_cells(state: GameState, target: Cell, radius: int) -> set[Cell]:
    """Pola, z których bomba dosięgnie celu (ta sama linia, zasięg, brak przeszkód po drodze)."""
    w = state.width
    cells: set[Cell] = set()
    for delta in (-w, w, -1, 1):
        c = target
        for _ in range(radius):
            c += delta
            if state.grid[c] != EMPTY:
                break
            cells.add(c)
    return cells


def box_neighbours(state: GameState) -> set[Cell]:
    w = state.width
    result: set[Cell] = set()
    for c, v in enumerate(state.grid):
        if v == BOX:
            for n in (c - w, c + w, c - 1, c + 1):
                if state.grid[n] == EMPTY:
                    result.add(n)
    return result


def best_nav_info(state: GameState, me: int, cfg: GameConfig,
                  timeline: list[TickInfo] | None = None,
                  *, can_bomb_now: bool | None = None,
                  kick_now: Action | None = None,
                  kick_checked: bool = False) -> tuple[Action | None, int]:
    """Najkrótsza bezpieczna droga BFS do pozycji ataku/skrzyni/kopnięcia.

    Zwraca `(pierwszy_krok_Action_lub_None, dystans_BFS_w_krokach)`.
    """
    if not state.players[me].alive:
        return None, 99
    # 1. Jeśli z obecnego pola można od razu ofensywnie kopnąć bombę — to cel o dystansie 1
    if not kick_checked:
        kick_now = best_kick_action(state, me, cfg)
    if kick_now is not None:
        return kick_now, 1

    w = state.width
    here = state.player_cell(me)
    opp = _opp_id(state, me)
    opp_alive = opp is not None and state.players[opp].alive
    opp_cell = state.player_cell(opp) if opp_alive else -1

    horizon = default_horizon(cfg)
    if (state.bombs or state.flames) and timeline is None:
        timeline = predict(state, horizon, cfg, absent=me)
    danger_set: set[Cell] = set()
    if timeline is not None:
        danger_set = set(danger_ticks(timeline).keys())

    if can_bomb_now is None:
        can_bomb_now = (
            state.players[me].bombs_used < cfg.max_bombs
            and bomb_is_useful(state, me, cfg)
        )

    attack_ring = cfg.physics.knock_range if cfg.physics.knockback else cfg.bomb_radius
    attack_targets = attack_cells(state, opp_cell, attack_ring) if opp_alive else set()
    if _any_can_kick(state, cfg) and opp_alive:
        # Pozycje w korytarzach prowadzących do wroga, z których można postawić i kopnąć bombę
        for delta in (-w, w, -1, 1):
            c = opp_cell
            for dist_k in range(1, 7):
                c += delta
                if state.grid[c] != EMPTY:
                    break
                if dist_k > attack_ring:
                    # Kierunek od `c` do `opp_cell` to `-delta`; za `c` musi być wolne pole `c + delta`
                    back_c = c + delta
                    front_c = c - delta
                    if state.grid[back_c] == EMPTY and state.grid[front_c] == EMPTY:
                        attack_targets.add(c)
        # Pozycje, z których można od razu kopnąć już leżącą na planszy bombę w stronę wroga
        ox, oy = state.players[opp].cell
        for b in state.bombs:
            if b.vx or b.vy:
                continue
            bx, by = int(b.x + 0.5), int(b.y + 0.5)
            b_cell = by * w + bx
            for dx, dy in DIR4:
                if (ox - bx) * dx + (oy - by) * dy > 0:
                    launch_cell = b_cell - dy * w - dx
                    front_cell = b_cell + dy * w + dx
                    if state.grid[launch_cell] == EMPTY and state.grid[front_cell] == EMPTY:
                        attack_targets.add(launch_cell)
    box_targets = box_neighbours(state)
    opp_adj = {opp_cell - w, opp_cell + w, opp_cell - 1, opp_cell + 1} if opp_alive else set()

    def _walkable(c: Cell) -> bool:
        if state.grid[c] != EMPTY or bomb_at(state, c) is not None:
            return False
        if state.obstacles and obstacle_at(state, c):
            return False
        if opp_alive and c == opp_cell:
            return False
        if c in danger_set:
            return False
        return True

    # BFS z `here` po bezpiecznych polach
    dist: dict[Cell, int] = {here: 0}
    first_step: dict[Cell, Action] = {}
    queue = deque([here])
    while queue:
        c = queue.popleft()
        d = dist[c]
        for a in MOVES:
            dx, dy = DIRECTIONS[a]
            n = c + dy * w + dx
            if n in dist or not _walkable(n):
                continue
            dist[n] = d + 1
            first_step[n] = first_step[c] if c != here else a
            queue.append(n)

    for target_group in (attack_targets, box_targets, opp_adj):
        if not target_group:
            continue
        reachable = [
            c for c in target_group
            if c in dist and (c != here or can_bomb_now)
        ]
        if reachable:
            best_c = min(reachable, key=lambda c: (dist[c], abs(c % w - (opp_cell % w if opp_alive else 4)) + abs(c // w - (opp_cell // w if opp_alive else 4))))
            d = dist[best_c]
            if d == 0:
                return None, 0
            return first_step[best_c], d

    return None, 99


def boxes_bucket(state: GameState) -> int:
    """0 = mało skrzyń (otwarta mapa), 1 = średnio, 2 = dużo."""
    n = sum(1 for v in state.grid if v == BOX)
    if n <= 4:
        return 0
    if n <= 12:
        return 1
    return 2


def _dist_bucket(d: int) -> int:
    if d <= 0:
        return 0
    if d <= 2:
        return 1
    if d <= 5:
        return 2
    return 3


def _kick_threat(state: GameState, me: int, cfg: GameConfig,
                 kick_act: Action | None = None) -> int:
    """0 brak; 1 bomba sąsiada (do kopnięcia); 2 lecąca bomba na linii; 3 ofensywne kopnięcie gotowe."""
    if not _me_can_kick(state, me, cfg) or not state.bombs:
        return 0
    if kick_act is not None:
        return 3
    mx, my = state.players[me].cell
    level = 0
    for b in state.bombs:
        bx, by = int(b.x + 0.5), int(b.y + 0.5)
        if b.vx or b.vy:
            if bx == mx or by == my:
                return 2
            continue
        manh = abs(bx - mx) + abs(by - my)
        if manh == 1 and (bx == mx or by == my):
            level = max(level, 1)
    return level


def _knock_near(state: GameState, me: int, cfg: GameConfig, timeline) -> int:
    """0 brak; 1 moje pole w strefie odrzutu (unikać ogłuszenia); 2 przeciwnik w strefie odrzutu (szansa na atak)."""
    if not cfg.physics.knockback or not timeline:
        return 0
    here = state.player_cell(me)
    for info in timeline[1:]:
        if here in info.knocks:
            return 1
    opp = _opp_id(state, me)
    if opp is not None and state.players[opp].alive:
        opp_cell = state.player_cell(opp)
        for info in timeline[1:]:
            if opp_cell in info.knocks:
                return 2
    return 0


def _obstacle_adj(state: GameState, me: int, cfg: GameConfig, timeline) -> int:
    """0 brak; 1 przeszkoda w sąsiedztwie; 2 moje pole zajęte w następnym ticku (ruchoma)."""
    if not cfg.physics.moving_obstacles or not state.obstacles:
        return 0
    from bomberman.engine.physics import obstacle_cells

    w = state.width
    here = state.player_cell(me)
    adj = {here + d for d in (-w, w, -1, 1)}
    now_occ: set[int] = set()
    moving = False
    for o in state.obstacles:
        now_occ.update(obstacle_cells(o, w))
        if o.vx or o.vy:
            moving = True
    level = 1 if (now_occ & adj) or here in now_occ else 0
    if timeline and len(timeline) > 1 and moving and here in timeline[1].occupied:
        if here not in now_occ:
            return 2
        level = max(level, 2)
    return level


def encode_state(state: GameState, me: int, cfg: GameConfig) -> str:
    """Zwraca stabilny klucz tekstowy reprezentujący skompresowany stan z perspektywy `me`.

    Sufiks `|kick|knock|obstacle` zawsze obecny (przy wyłączonej fizyce: 0|0|0).
    """
    if not state.players[me].alive:
        return "dead"
    opp = _opp_id(state, me)
    here = state.player_cell(me)
    horizon = default_horizon(cfg)

    eta = None
    can_escape = 1
    timeline = None
    cautious = None
    reach = None
    if state.bombs or state.flames or (cfg.physics.moving_obstacles and state.obstacles):
        timeline = predict(state, horizon, cfg, absent=me)
        cautious = timeline
        if _any_can_kick(state, cfg) and state.bombs:
            reach = opponent_reach(state, me, horizon)
            cautious = with_kick_threats(state, me, timeline, cfg, reach)
        ticks = danger_ticks(cautious)
        eta = ticks.get(here)
        if state.bombs or state.flames:
            can_escape = 1 if escape_path(state, me, cautious, cfg) is not None else 0
    fire = _bucket_eta(eta)

    dir_mask = dir_safety_mask(state, me, cfg, timeline=timeline, cautious=cautious)
    kick_act = best_kick_action(state, me, cfg) if (_me_can_kick(state, me, cfg) and state.bombs) else None
    knock = _knock_near(state, me, cfg, cautious) if (cfg.physics.enabled and cautious) else 0

    opp_alive = 1 if opp is not None and state.players[opp].alive else 0
    max_bombs = state.players[me].custom_max_bombs if getattr(state.players[me], "custom_max_bombs", None) is not None else cfg.max_bombs
    bomb_ready = 1 if state.players[me].bombs_used < max_bombs else 0
    physics = 1 if (cfg.physics.kick or cfg.physics.knockback or _any_can_kick(state, cfg)) else 0
    own_bomb = 0
    for b in state.bombs:
        if b.owner == me:
            own_bomb = 1 if b.timer <= 2 else 2
            break

    has_esc_bomb = (fire == 0 and bool(bomb_ready) and bomb_has_escape(state, me, cfg))
    safe_bomb = 1 if has_esc_bomb else 0
    is_useful_bomb = (has_esc_bomb and bomb_is_useful(state, me, cfg, escape_checked=True))
    useful = 1 if is_useful_bomb else 0

    if fire > 0 or knock == 1:
        esc_act = best_escape_action(state, me, cfg, timeline=timeline, cautious=cautious, reach=reach)
        esc_dir = _ACTION_CODE.get(esc_act, 5) if esc_act is not None else 5
        # Jeśli stoimy przy bombie (fire > 0), ale możemy ją od razu kopnąć — zachowaj kierunek kopnięcia w nav_dir!
        nav_dir = _ACTION_CODE.get(kick_act, 0) if kick_act is not None else 0
        dist_b = 1 if kick_act is not None else 0
        open_map = 0
    else:
        esc_dir = 0
        nav_act, nav_dist = best_nav_info(
            state, me, cfg, timeline=cautious,
            can_bomb_now=is_useful_bomb, kick_now=kick_act, kick_checked=True,
        )
        nav_dir = _ACTION_CODE.get(nav_act, 0) if nav_act is not None else 0
        dist_b = _dist_bucket(nav_dist)
        open_map = boxes_bucket(state)

    if cfg.physics.enabled:
        kick = _kick_threat(state, me, cfg, kick_act=kick_act)
        obst = _obstacle_adj(state, me, cfg, timeline)
    else:
        kick = knock = obst = 0

    return (
        f"{fire}|{can_escape}|{esc_dir}|{nav_dir}|{dir_mask}|"
        f"{opp_alive}|{bomb_ready}|{physics}|{own_bomb}|{safe_bomb}|"
        f"{dist_b}|{useful}|{open_map}|{kick}|{knock}|{obst}"
    )


def init_state_priors(table, key: str, legal: list[Action], alpha: float) -> None:
    """Jednokrotna inicjalizacja nagród kierunkowych dla wszystkich legalnych akcji w nowym stanie O(1)."""
    parts = key.split("|")
    if len(parts) < 15:
        return
    fire_code = parts[0]
    esc_code = int(parts[2])
    nav_code = int(parts[3])
    dir_mask = parts[4]
    safe_bomb = parts[9] == "1"
    useful_bomb = parts[11] == "1"
    kick_code = parts[13]
    knock_code = parts[14]

    for a in legal:
        if a == Action.BOMB:
            if fire_code != "0" or knock_code == "1" or not safe_bomb:
                r = -1.0
            elif useful_bomb:
                r = 0.60
            else:
                r = -0.50
        elif a == Action.STAY:
            r = -0.04 + (-0.85 if (fire_code != "0" or knock_code == "1") else 0.0)
        elif a in MOVES:
            idx = MOVES.index(a)
            safety = dir_mask[idx] if idx < len(dir_mask) else "2"
            code = idx + 1
            if safety == "0":
                r = -1.40
            elif kick_code == "3" and nav_code == code:
                r = 0.68
            elif fire_code != "0" or knock_code == "1":
                if esc_code == code and safety == "2":
                    r = 0.63
                elif safety == "2":
                    r = 0.55
                elif esc_code == code:
                    r = 0.25
                else:
                    r = -0.45
            else:
                if safety == "1":
                    r = -0.75
                elif nav_code == code:
                    r = 0.05 + (0.04 if knock_code == "2" else 0.0)
                else:
                    r = -0.01
        else:
            r = 0.0
        table.update(key, a.name, r, key, [], alpha, 0.0, True)
