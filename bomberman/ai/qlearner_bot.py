"""Bot AI: tabular Q-learning — domyślnie czysta polityka z tablicy Q."""

from __future__ import annotations

from pathlib import Path

from bomberman.ai.base import BaseBot
from bomberman.ai.danger import (
    default_horizon,
    escape_path,
    in_danger,
    opponent_reach,
    predict,
    with_kick_threats,
)
from bomberman.ai.features import (
    bomb_has_escape,
    bomb_is_useful,
    encode_state,
    init_state_priors,
)
from bomberman.ai.q_table import DEFAULT_TABLE_PATH, QTable
from bomberman.ai.telemetry import set_debug
from bomberman.config import GameConfig
from bomberman.engine.rules import bomb_at, legal_actions, step
from bomberman.engine.state import BOX, DIRECTIONS, MOVES, Action, GameState


class QLearnerBot(BaseBot):
    """Q-learning: decyzja akcji wyłącznie z tablicy Q (czysta polityka).

    Domyślnie (`safe_play=False`): tylko argmax Q / ε-greedy — bez BFS i filtrów akcji.
    Opcjonalna hybryda (`safe_play=True`, do eksperymentów A/B):
    1. jeśli pole jest / będzie w ogniu → pierwszy krok `escape_path` (BFS),
    2. wśród legalnych: filtr `_safe_actions` + BOMB tylko gdy `bomb_is_useful`,
    3. argmax Q.

    W treningu (`learn=True`) `bomb_explore` zwiększa szansę **użytecznego** BOMB przy ε-greedy.
    """

    name = "qlearner"

    def __init__(self, cfg: GameConfig, seed: int = 0, table: QTable | None = None,
                 table_path: str | Path | None = None, epsilon: float = 0.0,
                 alpha: float = 0.1, gamma: float = 0.95,
                 learn: bool = False, safe_play: bool = False,
                 bomb_explore: float = 0.0) -> None:
        super().__init__(cfg, seed)
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon
        self.learn = learn
        self.safe_play = safe_play
        self.bomb_explore = bomb_explore
        self._last_key: str | None = None
        self._last_action: Action | None = None
        self._prev_cell: int | None = None
        self._curr_cell: int | None = None
        self._last_was_kick: bool = False
        self._last_box_count: int = -1
        self._edge_counts: dict[tuple[int, Action], int] = {}
        self._bomb_counts: dict[int, int] = {}
        if table is not None:
            self.table = table
        else:
            path = Path(table_path) if table_path else DEFAULT_TABLE_PATH
            if not path.exists():
                raise FileNotFoundError(
                    f"Brak tablicy Q: {path}. Uruchom: python -m bomberman train")
            self.table = QTable.load(path, include_visits=learn, use_cache=not learn)

    def act(self, state: GameState, me: int, precomputed_key: str | None = None) -> Action:
        if state.tick <= 1:
            self._prev_cell = None
            self._curr_cell = None
            self._last_key = None
            self._last_action = None
            self._last_was_kick = False
            self._last_box_count = -1
            self._edge_counts.clear()
            self._bomb_counts.clear()

        p = state.players[me]
        if not p.alive or p.stunned:
            set_debug(self, family="rl", ops=0, detail="stunned", mode="stunned",
                      rationale="ogłuszony / martwy")
            self._last_key = None
            self._last_action = None
            self._last_was_kick = False
            return Action.STAY

        box_count = sum(1 for v in state.grid if v == BOX)
        if box_count != self._last_box_count:
            self._last_box_count = box_count
            self._edge_counts.clear()
            self._bomb_counts.clear()

        here = state.player_cell(me)
        # Wykrycie kolizji czołowej (targets[0] == targets[1]): ruch nie zmienił pozycji i nie był kopnięciem bomby
        collided_action: Action | None = None
        if (self._curr_cell is not None and self._curr_cell == here
                and self._last_action in MOVES and not self._last_was_kick):
            collided_action = self._last_action

        if self._curr_cell is not None and self._curr_cell != here:
            self._prev_cell = self._curr_cell
        self._curr_cell = here

        legal = legal_actions(state, me, self.cfg)
        key = precomputed_key if precomputed_key is not None else encode_state(state, me, self.cfg)

        # Hybryda (opcjonalna): ucieczka BFS — wyłączona przy czystej polityce.
        if self.safe_play and not self.learn and (state.bombs or state.flames):
            horizon = default_horizon(self.cfg)
            timeline = predict(state, horizon, self.cfg, absent=me)
            if in_danger(timeline, here):
                reach = opponent_reach(state, me, horizon)
                cautious = with_kick_threats(state, me, timeline, self.cfg, reach)
                path = None
                attempts = [(cautious, reach), (cautious, None)] if cautious is not timeline else []
                attempts += [(timeline, reach), (timeline, None)]
                for tl, contested in attempts:
                    path = escape_path(state, me, tl, self.cfg, contested=contested)
                    if path is not None:
                        break
                if path is None:
                    path = escape_path(state, me, timeline, self.cfg, best_effort=True)
                action = self._follow_path(state, path, legal)
                plan = [[c % state.width, c // state.width] for c in (path or [here])]
                set_debug(self, family="rl", ops=len(path or []), detail="escape_override",
                          mode="escape", plan=plan, values=self.table.values_for(key, legal),
                          rationale=f"ucieczka BFS → {action.name} (zagrożenie ogniem)")
                self._last_key, self._last_action = key, action
                return action

        candidates = legal
        if self.safe_play and not self.learn:
            safe = self._safe_actions(state, me, legal)
            if safe:
                candidates = safe

        if key != "dead" and key not in self.table.data:
            init_state_priors(self.table, key, legal, alpha=1.0)
        values = self.table.values_for(key, candidates)
        exploring = self.learn and self.epsilon > 0 and self.rng.random() < self.epsilon
        if exploring:
            action = self._explore_action(state, me, legal, key)
            mode = "explore"
            rationale = f"ε-explore → {action.name}"
        else:
            pool = list(candidates)
            parts = key.split("|")
            fire_code = parts[0] if len(parts) > 4 else "0"
            nav_code = int(parts[3]) if len(parts) > 4 else 0
            dir_mask = parts[4] if len(parts) > 4 else "2222"
            useful_code = parts[11] if len(parts) > 11 else "0"
            knock_code = parts[14] if len(parts) > 14 else "0"
            w = state.width

            def _is_safe_choice(a: Action) -> bool:
                if a in MOVES:
                    idx = MOVES.index(a)
                    return idx < len(dir_mask) and dir_mask[idx] == "2"
                if a == Action.BOMB:
                    return useful_code == "1" and self._bomb_counts.get(here, 0) < 2
                if a == Action.STAY:
                    return fire_code == "0" and knock_code != "1"
                return False

            # 1. Przełamanie kolizji czołowej na spornym polu (targets[0] == targets[1])
            if collided_action is not None and collided_action in pool and len(pool) > 1:
                if (state.tick + me) % 2 == 0 or self._edge_counts.get((here, collided_action), 0) >= 2:
                    alt_safe = [a for a in pool if a != collided_action and _is_safe_choice(a)]
                    if alt_safe:
                        pool = alt_safe

            # 2. Przełamanie pętli stawiania bomb w tym samym narożniku (AI vs AI deadlock)
            if fire_code == "0" and Action.BOMB in pool and self._bomb_counts.get(here, 0) >= 2:
                safe_moves = [a for a in pool if a in MOVES and _is_safe_choice(a)]
                if safe_moves:
                    pool = [a for a in pool if a != Action.BOMB]

            # 3. Anty-oscylacja z pamięcią poprzedniego pola (nie blokuje kopnięcia bomby!)
            if self._prev_cell is not None and self._last_action != Action.BOMB:
                backtrack = None
                for m in MOVES:
                    dx, dy = DIRECTIONS[m]
                    target_c = here + dy * w + dx
                    if target_c == self._prev_cell and bomb_at(state, target_c) is None:
                        backtrack = m
                        break
                if backtrack in pool and len(pool) > 1:
                    if fire_code == "0" and knock_code != "1":
                        safe_others = [a for a in pool if a != backtrack and _is_safe_choice(a) and a != Action.STAY]
                        if safe_others:
                            pool = safe_others

            # 4. Wybór akcji z tłumieniem wielokrotnych powtórzeń (here, a) na bezpiecznych polach
            safe_pool = [a for a in pool if _is_safe_choice(a) and a != Action.STAY]
            if fire_code == "0" and knock_code != "1" and len(safe_pool) > 1 and not self.learn:
                def _eff_q(a: Action) -> float:
                    rep = self._edge_counts.get((here, a), 0)
                    nav_bonus = 0.08 if (1 <= nav_code <= 4 and a == MOVES[nav_code - 1]) else 0.0
                    return values[a.name] + nav_bonus - 0.22 * rep

                best_eff = max(_eff_q(a) for a in safe_pool)
                best_raw_unsafe = max(
                    (values[a.name] for a in pool if a not in safe_pool),
                    default=-999.0,
                )
                if max(values[a.name] for a in safe_pool) >= best_raw_unsafe - 1e-9:
                    choices = [a for a in safe_pool if _eff_q(a) >= best_eff - 1e-12]
                    best = max(values[a.name] for a in choices)
                else:
                    best = max(values[a.name] for a in pool)
                    choices = [a for a in pool if values[a.name] >= best - 1e-12]
            else:
                best = max(values[a.name] for a in pool)
                choices = [a for a in pool if values[a.name] >= best - 1e-12]

            if len(choices) > 1 and Action.STAY in choices and any(a != Action.STAY for a in choices):
                choices = [a for a in choices if a != Action.STAY]
            action = choices[0] if len(choices) == 1 else self.rng.choice(choices)
            mode = "exploit"
            rationale = f"max Q → {action.name} ({best:+.3f})"
            if Action.BOMB in legal and Action.BOMB not in candidates:
                if not bomb_has_escape(state, me, self.cfg):
                    rationale += "; BOMB zablokowany (brak ucieczki)"
                else:
                    rationale += "; BOMB zbędny (brak zagrożenia / skrzyń)"

        set_debug(self, family="rl", ops=1 + len(candidates),
                  detail=f"q_lookup states={self.table.n_states}",
                  mode=mode, values=self.table.values_for(key, legal), rationale=rationale)
        self._last_key = key
        self._last_action = action
        if action in MOVES:
            dx, dy = DIRECTIONS[action]
            self._last_was_kick = bomb_at(state, here + dy * state.width + dx) is not None
        else:
            self._last_was_kick = False
        self._edge_counts[(here, action)] = self._edge_counts.get((here, action), 0) + 1
        if action == Action.BOMB:
            self._bomb_counts[here] = self._bomb_counts.get(here, 0) + 1
        return action

    def _explore_action(self, state: GameState, me: int, legal: list[Action], key: str = "") -> Action:
        """ε-greedy ze wspomaganiem eksploracji z cech zakodowanych już w `key` (O(1))."""
        parts = key.split("|") if key else []
        if len(parts) >= 14:
            fire_code = parts[0]
            esc_code = int(parts[2])
            nav_code = int(parts[3])
            useful_code = parts[11]
            kick_code = parts[13]
            if kick_code == "3" and 1 <= nav_code <= 4 and self.rng.random() < max(0.65, self.bomb_explore):
                kick_act = MOVES[nav_code - 1]
                if kick_act in legal:
                    return kick_act
            if fire_code != "0" and 1 <= esc_code <= 4 and self.rng.random() < 0.65:
                esc_act = MOVES[esc_code - 1]
                if esc_act in legal:
                    return esc_act
            if (self.bomb_explore > 0 and Action.BOMB in legal
                    and useful_code == "1" and self.rng.random() < self.bomb_explore):
                return Action.BOMB
            if fire_code == "0" and 1 <= nav_code <= 4 and self.rng.random() < 0.50:
                nav_act = MOVES[nav_code - 1]
                if nav_act in legal:
                    return nav_act
        elif (self.bomb_explore > 0 and Action.BOMB in legal
              and self.rng.random() < self.bomb_explore
              and bomb_is_useful(state, me, self.cfg)):
            return Action.BOMB
        moves = [a for a in legal if a != Action.STAY] or legal
        return self.rng.choice(moves)

    def _follow_path(self, state: GameState, path: list | None, legal: list[Action]) -> Action:
        if not path or len(path) < 2 or path[1] == path[0]:
            return Action.STAY if Action.STAY in legal else legal[0]
        w = state.width
        d = path[1] - path[0]
        action = Action.STAY
        if d == -w:
            action = Action.UP
        elif d == w:
            action = Action.DOWN
        elif d == -1:
            action = Action.LEFT
        elif d == 1:
            action = Action.RIGHT
        return action if action in legal else (Action.STAY if Action.STAY in legal else legal[0])

    def _safe_actions(self, state: GameState, me: int, legal: list[Action]) -> list[Action]:
        """Przeżycie 1 tick + po ruchu nadal da się uciec, gdy są bomby; BOMB tylko z ucieczką."""
        safe: list[Action] = []
        bombs_out = bool(state.bombs or state.flames)
        for a in legal:
            if a == Action.BOMB:
                # tylko bezpieczna I sensowna bomba (nie na pustej mapie „dla sportu”)
                if bomb_is_useful(state, me, self.cfg):
                    safe.append(a)
                continue
            sim = state.clone()
            actions = [Action.STAY, Action.STAY]
            actions[me] = a
            step(sim, actions, self.cfg, record=False)
            if not sim.players[me].alive:
                continue
            if bombs_out or a == Action.BOMB:
                # po kroku musi istnieć ucieczka (nie wolno „stać na bombie do wybuchu”)
                if sim.bombs or sim.flames:
                    if not self._still_escapable(sim, me):
                        continue
            safe.append(a)
        return safe

    def _still_escapable(self, state: GameState, me: int) -> bool:
        if not state.players[me].alive:
            return False
        if not state.bombs and not state.flames:
            return True
        horizon = default_horizon(self.cfg)
        timeline = predict(state, horizon, self.cfg, absent=me)
        if not in_danger(timeline, state.player_cell(me)):
            return True
        reach = opponent_reach(state, me, horizon)
        return escape_path(state, me, timeline, self.cfg, contested=reach) is not None

    def learn_from(self, prev_state: GameState, me: int, action: Action, reward: float,
                   next_state: GameState, done: bool,
                   prev_key: str | None = None, next_key: str | None = None) -> None:
        if not self.learn:
            return
        key = prev_key if prev_key is not None else encode_state(prev_state, me, self.cfg)
        nxt_key = next_key if next_key is not None else (
            "dead" if not next_state.players[me].alive else encode_state(next_state, me, self.cfg)
        )
        next_legal = legal_actions(next_state, me, self.cfg) if next_state.players[me].alive else []
        self.table.update(key, action.name, reward, nxt_key, next_legal,
                          self.alpha, self.gamma, done)
