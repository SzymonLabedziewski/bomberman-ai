extends Control
## Scena gry. Dwa tryby:
## - "replay": odtwarza klatki powtórki (z pliku albo z serwera),
## - "live": gra na żywo; Python prowadzi grę i co tick przysyła stan, Godot wysyła wejście gracza.
## Godot niczego nie liczy, tylko rysuje stany przysłane przez Pythona.

const BoardView := preload("res://scripts/board_view.gd")
const SPEEDS := [1.0, 2.0, 4.0, 6.0, 8.0, 10.0, 15.0, 20.0, 30.0]
const PLAYER_HEX := ["4ea8ff", "ff5d73", "3dcc8a", "e8a838"]
const MODE_NAMES := {
	"escape": "ucieczka", "survive": "ratunek (brak ucieczki)", "attack": "atak", "approach": "podchodzenie",
	"flank": "flankowanie", "kick": "kopnięcie",
	"yield": "ustępowanie pola", "wait": "czekanie", "stunned": "ogłuszony", "montecarlo": "symulacje",
	"random": "losowy", "randomsafe": "losowy bezpieczny",
	"loot": "zbieranie nagrody",
	"pure_ai": "Pure AI (100% sieć)",
}
const FAMILY_NAMES := {"random": "losowy", "search": "algorytm", "rl": "AI (RL)", "human": "człowiek"}
const KEYS_WSAD := {KEY_W: "UP", KEY_S: "DOWN", KEY_A: "LEFT", KEY_D: "RIGHT"}
const KEYS_ARROWS := {KEY_UP: "UP", KEY_DOWN: "DOWN", KEY_LEFT: "LEFT", KEY_RIGHT: "RIGHT"}

var board: BoardView
var board_area: Control
var title_label: Label
var info_label: RichTextLabel
var pause_button: Button
var rematch_button: Button
var speed_label: Label
var slider: HSlider
var help_label: Label
var danger_check: CheckBox
var plans_check: CheckBox

var live := false
var frames: Array = []
var frame_idx := 0
var playing := true
var current_tps := 6.0
var humans: Array[int] = []
var _held := ["", "", "", ""]
var _accum := 0.0
var _slider_lock := false
var _live_over := false
var _last_compute_totals: Array = []

# -- tryb czasu rzeczywistego --
var realtime := false                 # gra na żywo w silniku czasu rzeczywistego
var _dirs: Array = [[], [], [], []]   # trzymane kierunki każdego gracza (od najstarszego)
var _rt_grid: Array = []
var _rt_floor: Array = []
var _rt_debug: Dictionary = {}
var _snap_arrival := 0
var _snap_interval := 0.016
var _prev_snap_t := -1.0
var _last_info_ms := 0


func _ready() -> void:
	live = AppState.mode == "live"
	realtime = live and str(AppState.live.get("engine", "realtime")) == "realtime"
	var wanted: float = AppState.cli_tps if AppState.cli_tps > 0.0 else float(AppState.live.get("tps", 6.0))
	if live or AppState.cli_tps > 0.0:
		current_tps = clampf(wanted, 0.5, 60.0)
	var replay_meta: Dictionary = {} if live else AppState.replay.get("meta", {})
	var replay_rt := str(replay_meta.get("engine", "")) == "realtime"
	if replay_rt:
		current_tps = float(replay_meta.get("fps", 20.0))
	_build_ui()
	if realtime or replay_rt:
		board.player_trail = false
		board.velocity_scale = 0.15
	if live:
		_start_live()
		return
	frames = AppState.replay.get("frames", [])
	if frames.is_empty():
		title_label.text = "Brak powtórki"
		return
	slider.max_value = frames.size() - 1
	_show_frame(0, false)
	_fit_board()
	_update_controls()


func _process(delta: float) -> void:
	if realtime:
		_rt_process()
		return
	if live or not playing or frames.is_empty():
		return
	if frame_idx >= frames.size() - 1:
		playing = false
		_update_controls()
		if AppState.autoquit:
			print("Powtórka zakończona: %d klatek, wynik: %s" % [frames.size(), _result_text(frames[-1]["winner"])])
			get_tree().quit()
		return
	_accum += delta
	var period := 1.0 / tps()
	if _accum >= period:
		_accum -= period
		_show_frame(frame_idx + 1, true)


func tps() -> float:
	return current_tps


# --- gra na żywo ---

func _start_live() -> void:
	humans.clear()
	_live_over = false
	playing = true
	_last_compute_totals.clear()
	var s: Dictionary = AppState.live
	AppState._normalize_players()
	var names: Array = s.get("players", [s.get("p1", "human"), s.get("p2", "planner")])
	for seat in range(names.size()):
		if str(names[seat]) == "human":
			humans.append(seat)
	_held = []
	_dirs = []
	for _i in names.size():
		_held.append("")
		_dirs.append([])
	if not Net.message.is_connected(_on_net_message):
		Net.message.connect(_on_net_message)
	if not Net.disconnected.is_connected(_on_disconnected):
		Net.disconnected.connect(_on_disconnected)
	_rt_grid = []
	_rt_floor = []
	_rt_debug = {}
	var msg := s.duplicate(true)
	msg["type"] = "start"
	msg["tps"] = tps()
	msg["engine"] = "realtime" if realtime else "classic"
	msg["players"] = names.duplicate()
	msg["p1"] = names[0]
	msg["p2"] = names[1]
	if not Net.send(msg):
		title_label.text = "Brak połączenia z serwerem"
	elif realtime:
		_send_overlays()
	help_label.text = _live_help()
	_update_controls()


# --- tryb czasu rzeczywistego ---

func _send_overlays() -> void:
	Net.send({"type": "control", "cmd": "overlays", "danger": board.show_danger, "plans": board.show_plans})


## Co klatkę ustawia ułamek drogi między poprzednim a bieżącym snapshotem (płynny ruch).
func _rt_process() -> void:
	if board == null or board.state.is_empty():
		return
	var elapsed := float(Time.get_ticks_msec() - _snap_arrival) / 1000.0
	board.alpha = clampf(elapsed / maxf(_snap_interval, 0.001), 0.0, 1.0)


func _on_rt_map(msg: Dictionary) -> void:
	_rt_grid = msg["grid"]
	_rt_floor = msg["floor"]
	_rt_debug = {}
	board.prev = {}
	board.state = {
		"width": msg["width"], "height": msg["height"], "grid": _rt_grid, "floor": _rt_floor,
		"players": [], "bombs": [], "obstacles": [], "flames": [], "items": [], "events": [],
		"tick": 0, "done": false, "winner": null, "debug": {},
	}
	_fit_board()
	board.refresh_static()


func _on_rt_map_delta(msg: Dictionary) -> void:
	for c in msg.get("cells", []):
		var x := int(c[0])
		var y := int(c[1])
		var row: String = _rt_grid[y]
		_rt_grid[y] = row.substr(0, x) + str(c[2]) + row.substr(x + 1)
	board.state["grid"] = _rt_grid
	board.refresh_static()


func _on_rt_snapshot(msg: Dictionary) -> void:
	if _rt_grid.is_empty():
		return
	var first: bool = board.state.get("players", []).is_empty()
	msg["width"] = board.state["width"]
	msg["height"] = board.state["height"]
	msg["grid"] = _rt_grid
	msg["floor"] = _rt_floor
	if msg.has("debug"):
		_rt_debug = msg["debug"]
	msg["debug"] = _rt_debug
	var now := Time.get_ticks_msec()
	var sim_t := float(msg.get("t", -1.0))
	if _prev_snap_t >= 0.0 and sim_t > _prev_snap_t:
		_snap_interval = clampf(sim_t - _prev_snap_t, 0.008, 0.1)
	else:
		_snap_interval = clampf(float(now - _snap_arrival) / 1000.0, 0.008, 0.1)
	_prev_snap_t = sim_t
	_snap_arrival = now
	board.push_realtime(msg)
	if first:
		var names := PackedStringArray()
		for p in msg["players"]:
			names.append(str(p.get("name", "")))
		title_label.text = "Na żywo: " + " vs ".join(names)
		board.alpha = 1.0
	if first or msg["done"] or now - _last_info_ms >= 100:
		_last_info_ms = now
		_update_info(msg)


func _on_rematch() -> void:
	if not live:
		_show_frame(0, false)
		playing = true
		_update_controls()
		return
	board.state = {}
	board.prev = {}
	_prev_snap_t = -1.0
	_start_live()


func _on_net_message(msg: Dictionary) -> void:
	match msg.get("type", ""):
		"map":
			if realtime:
				_on_rt_map(msg)
		"map_delta":
			if realtime:
				_on_rt_map_delta(msg)
		"snapshot":
			if realtime:
				_on_rt_snapshot(msg)
		"state":
			var first: bool = board.state.is_empty()
			board.set_state(msg, 0.0 if first else 0.85 / tps())
			if first:
				var names := PackedStringArray()
				for p in msg["players"]:
					names.append(str(p.get("name", "")))
				title_label.text = "Na żywo: " + " vs ".join(names)
				_fit_board()
			_update_info(msg)
		"game_over":
			_live_over = true
			playing = false
			var stats: Dictionary = msg.get("stats", {})
			_last_compute_totals = stats.get("compute_totals", [])
			if board.state:
				_update_info(board.state)
			_update_controls()
			if AppState.autoquit:
				print("Gra na żywo zakończona po %d tickach, wynik: %s" % [int(msg["ticks"]), _result_text(msg["winner"])])
				get_tree().quit()
		"error":
			title_label.text = "Błąd: %s" % msg.get("message", "")
			if AppState.autoquit:
				printerr("Błąd serwera: %s" % msg.get("message", ""))
				get_tree().quit(1)


func _on_disconnected() -> void:
	title_label.text = "Utracono połączenie z serwerem"


func _send_input(pid: int, action: String) -> void:
	Net.send({"type": "input", "action": action, "player": pid})


## Tryb czasu rzeczywistego: wysyłamy pełny stan trzymanych kierunków przy każdej zmianie
## (naciśnięcie i puszczenie klawisza) oraz zdarzenia BOMB/THROW, więc żadne wciśnięcie nie ginie.
func _send_rt_input(pid: int, actions: Array = []) -> void:
	Net.send({"type": "input_state", "player": pid, "dirs": _dirs[pid], "actions": actions})


func _rt_binding(code: Key) -> Array:
	## Zwraca [pid, akcja] dla klawisza albo [-1, ""].
	if humans.is_empty():
		return [-1, ""]
	if humans.size() == 1:
		var pid: int = humans[0]
		if KEYS_WSAD.has(code):
			return [pid, KEYS_WSAD[code]]
		if KEYS_ARROWS.has(code):
			return [pid, KEYS_ARROWS[code]]
		if code in [KEY_SPACE, KEY_ENTER, KEY_KP_ENTER]:
			return [pid, "BOMB"]
		if code in [KEY_E, KEY_SHIFT]:
			return [pid, "THROW"]
		return [-1, ""]
	var a: int = humans[0]
	var b: int = humans[1]
	if KEYS_WSAD.has(code):
		return [a, KEYS_WSAD[code]]
	if code == KEY_SPACE:
		return [a, "BOMB"]
	if code == KEY_E:
		return [a, "THROW"]
	if KEYS_ARROWS.has(code):
		return [b, KEYS_ARROWS[code]]
	if code in [KEY_ENTER, KEY_KP_ENTER]:
		return [b, "BOMB"]
	if code in [KEY_SHIFT, KEY_SLASH, KEY_KP_0]:
		return [b, "THROW"]
	return [-1, ""]


func _human_key_rt(key: InputEventKey) -> bool:
	var bind := _rt_binding(key.keycode)
	var pid: int = bind[0]
	var action: String = bind[1]
	if pid < 0:
		return false
	if key.echo:
		return true
	if action == "BOMB" or action == "THROW":
		if key.pressed:
			_send_rt_input(pid, [action])
		return true
	var dirs: Array = _dirs[pid]
	dirs.erase(action)
	if key.pressed:
		dirs.append(action)
	_send_rt_input(pid)
	return true


func _input(event: InputEvent) -> void:
	if not realtime:
		return
	var key := event as InputEventKey
	if key != null and _human_key_rt(key):
		get_viewport().set_input_as_handled()


func _notification(what: int) -> void:
	# Po utracie fokusu okna nie dostaniemy "puszczenia" klawiszy, więc zerujemy trzymane kierunki.
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT and realtime:
		for pid in humans:
			_dirs[pid] = []
			_send_rt_input(pid)


func _human_key(key: InputEventKey) -> bool:
	if humans.is_empty():
		return false
	var code := key.keycode
	var pid := -1
	var action := ""
	if humans.size() == 1:
		pid = humans[0]
		action = KEYS_WSAD.get(code, KEYS_ARROWS.get(code, ""))
		if code in [KEY_SPACE, KEY_ENTER, KEY_KP_ENTER]:
			action = "BOMB"
	else:
		if KEYS_WSAD.has(code) or code == KEY_SPACE:
			pid = humans[0]
			action = "BOMB" if code == KEY_SPACE else KEYS_WSAD[code]
		elif KEYS_ARROWS.has(code) or code in [KEY_ENTER, KEY_KP_ENTER]:
			pid = humans[1]
			action = "BOMB" if code in [KEY_ENTER, KEY_KP_ENTER] else KEYS_ARROWS[code]
	if action == "" or pid < 0:
		return false
	if key.echo:
		return true
	if key.pressed:
		if action != "BOMB" and pid < _held.size():
			_held[pid] = action
		_send_input(pid, action)
	elif action != "BOMB" and pid < _held.size() and _held[pid] == action:
		_held[pid] = ""
		_send_input(pid, "STAY")
	return true


func _live_help() -> String:
	var lines := PackedStringArray()
	if humans.size() == 1:
		var mark := "ABCD"[humans[0]] if humans[0] < 4 else str(humans[0] + 1)
		lines.append("Ty grasz jako %s: strzałki lub WSAD, bomba: Spacja" % mark)
	elif humans.size() == 2:
		var m0 := "ABCD"[humans[0]] if humans[0] < 4 else str(humans[0] + 1)
		var m1 := "ABCD"[humans[1]] if humans[1] < 4 else str(humans[1] + 1)
		lines.append("%s: WSAD + Spacja    %s: strzałki + Enter" % [m0, m1])
	if realtime:
		if humans.size() == 2:
			lines.append("Rzut bombą (po zdobyciu): A = E, B = Shift lub /")
		else:
			lines.append("Rzut bombą (po zdobyciu): E lub Shift")
		lines.append("P: pauza   R: rewanż   Esc: menu")
	else:
		lines.append("P: pauza   N: krok   +/-: prędkość   R: rewanż   Esc: menu")
	lines.append("1/2: nakładki zagrożeń i ścieżek AI")
	return "\n".join(lines)


# --- sterowanie (wspólne) ---

func _unhandled_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null:
		return
	if live and not realtime and _human_key(key):
		get_viewport().set_input_as_handled()
		return
	if not key.pressed or key.echo:
		return
	match key.keycode:
		KEY_P:
			_toggle_pause()
		KEY_R:
			_on_rematch()
		KEY_SPACE:
			if humans.is_empty():
				_toggle_pause()
		KEY_N, KEY_PERIOD:
			_step(1)
		KEY_RIGHT:
			if not live:
				_step(1)
		KEY_LEFT, KEY_COMMA:
			if not live:
				_step(-1)
		KEY_EQUAL, KEY_PLUS, KEY_KP_ADD:
			_change_speed(1)
		KEY_MINUS, KEY_KP_SUBTRACT:
			_change_speed(-1)
		KEY_1:
			_toggle_overlay("danger")
		KEY_2:
			_toggle_overlay("plans")
		KEY_ESCAPE:
			_back()


func _toggle_pause() -> void:
	if live:
		if _live_over:
			return
		playing = not playing
		Net.send({"type": "control", "cmd": "resume" if playing else "pause"})
	else:
		if frames.is_empty():
			return
		if not playing and frame_idx >= frames.size() - 1:
			_show_frame(0, false)
		playing = not playing
		_accum = 0.0
	_update_controls()


func _step(delta: int) -> void:
	if realtime:
		return
	if live:
		if delta > 0 and not _live_over:
			playing = false
			Net.send({"type": "control", "cmd": "step"})
			_update_controls()
		return
	if frames.is_empty():
		return
	playing = false
	_show_frame(frame_idx + delta, delta > 0)
	_update_controls()


func _change_speed(delta: int) -> void:
	if realtime:
		return
	if delta > 0:
		var next_val := current_tps + 2.0
		for s in SPEEDS:
			if s > current_tps + 0.1:
				next_val = s
				break
		current_tps = clampf(next_val, 1.0, 30.0)
	else:
		var prev_val := current_tps - 2.0
		for i in range(SPEEDS.size() - 1, -1, -1):
			if SPEEDS[i] < current_tps - 0.1:
				prev_val = SPEEDS[i]
				break
		current_tps = clampf(prev_val, 1.0, 30.0)
	if live:
		AppState.live["tps"] = current_tps
		AppState.save_settings()
		Net.send({"type": "control", "cmd": "speed", "value": tps()})
	_update_controls()


func _toggle_overlay(overlay: String) -> void:
	var enabled := not (board.show_danger if overlay == "danger" else board.show_plans)
	_set_overlay(overlay, enabled)


func _set_overlay(overlay: String, enabled: bool) -> void:
	board.set_overlay(overlay, enabled)
	if overlay == "danger" and danger_check != null and danger_check.button_pressed != enabled:
		danger_check.set_pressed_no_signal(enabled)
	elif overlay == "plans" and plans_check != null and plans_check.button_pressed != enabled:
		plans_check.set_pressed_no_signal(enabled)
	if realtime:
		_send_overlays()


func _back() -> void:
	if live:
		Net.send({"type": "control", "cmd": "stop"})
	get_tree().change_scene_to_file("res://scenes/Menu.tscn")


# --- powtórka ---

func _show_frame(i: int, animate: bool) -> void:
	frame_idx = clampi(i, 0, frames.size() - 1)
	var s: Dictionary = frames[frame_idx]
	board.set_state(s, 0.9 / tps() if animate else 0.0)
	_slider_lock = true
	slider.value = frame_idx
	_slider_lock = false
	_update_info(s)


func _on_slider(value: float) -> void:
	if _slider_lock or frames.is_empty():
		return
	playing = false
	_show_frame(int(value), false)
	_update_controls()


# --- panel informacji ---

func _update_controls() -> void:
	pause_button.text = "Pauza" if playing else "Wznów"
	var t_val := tps()
	if realtime:
		speed_label.text = "czas rzecz."
		return
	speed_label.text = "%d t/s" % int(t_val) if is_equal_approx(t_val, roundf(t_val)) else "%.1f t/s" % t_val


func _format_action(act: String) -> String:
	match act:
		"UP": return "↑ Góra"
		"DOWN": return "↓ Dół"
		"LEFT": return "← Lewo"
		"RIGHT": return "→ Prawo"
		"STAY": return "— Czeka"
		"BOMB": return "💣 Bomba"
		"THROW": return "🎯 Rzut"
		"BOMB_UP": return "💣↑ Bomba + Góra"
		"BOMB_DOWN": return "💣↓ Bomba + Dół"
		"BOMB_LEFT": return "💣← Bomba + Lewo"
		"BOMB_RIGHT": return "💣→ Bomba + Prawo"
		_: return act


func _format_action_short(act: String) -> String:
	match act:
		"UP": return "↑"
		"DOWN": return "↓"
		"LEFT": return "←"
		"RIGHT": return "→"
		"STAY": return "—"
		"BOMB": return "💣"
		"THROW": return "🎯"
		"BOMB_UP": return "💣↑"
		"BOMB_DOWN": return "💣↓"
		"BOMB_LEFT": return "💣←"
		"BOMB_RIGHT": return "💣→"
		_: return act


func _format_stats(st: Dictionary) -> String:
	var parts := PackedStringArray()
	parts.append("bomby: [b]%d[/b]" % int(st.get("bombs", 1)))
	parts.append("zasięg: [b]%d[/b]" % int(st.get("radius", 2)))
	var sp := float(st.get("speed", 0.0))
	if sp > 0.0:
		parts.append("szybkość: [b]%.1f[/b]" % sp)
	var text := "  " + " · ".join(parts)
	if st.get("kick", false):
		text += "  [color=#c084fc][b][kopanie][/b][/color]"
	var tr: Variant = st.get("throw", 0)
	if tr:
		var badge: String = "[rzut lv 2]" if int(tr) >= 2 else "[rzut]"
		text += "  [color=#38bdf8][b]%s[/b][/color]" % badge
	return text


func _format_compute(c: Dictionary) -> String:
	var ms := float(c.get("wall_ms", 0.0))
	var ops := int(c.get("ops", 0))
	var detail := str(c.get("detail", ""))
	var text := "%.1f ms · %d ops" % [ms, ops]
	if detail != "":
		text += " (%s)" % detail
	return text


static func _result_text(winner: Variant) -> String:
	if winner == null or int(winner) < 0:
		return "remis"
	var w := int(winner)
	var mark := "ABCD"[w] if w < 4 else str(w + 1)
	return "wygrywa " + mark


func _format_values(values: Dictionary) -> String:
	var pairs: Array = []
	for action in values:
		pairs.append([float(values[action]), str(action)])
	pairs.sort_custom(func(a: Array, b: Array) -> bool: return float(a[0]) > float(b[0]))
	var parts := PackedStringArray()
	var count := mini(pairs.size(), 3)
	for i in range(count):
		var p: Array = pairs[i]
		var icon: String = _format_action_short(str(p[1]))
		parts.append("%s [b]%+.2f[/b]" % [icon, float(p[0])])
	return "  ·  ".join(parts)


func _update_info(s: Dictionary) -> void:
	var show_dev_stats: bool = AppState.dev_mode or not live
	var debug: Dictionary = s.get("debug", {})
	var modes: Dictionary = debug.get("modes", {})
	var actions: Dictionary = debug.get("actions", {})
	var values: Dictionary = debug.get("values", {})
	var families: Dictionary = debug.get("families", {})
	var compute: Dictionary = debug.get("compute", {})
	var rationales: Dictionary = debug.get("rationales", {})
	var lines := PackedStringArray()

	var players: Array = s.get("players", [])
	var alive_count := 0
	for p in players:
		if p.get("alive", false):
			alive_count += 1

	if live and realtime:
		lines.append("[b]Czas: %d s[/b]  ·  [color=#94a3b8]W grze: %d/%d[/color]" % [
			int(ceilf(float(s.get("time_left", 0.0)))), alive_count, players.size()])
	elif live:
		lines.append("[b]Krok: %d[/b]  ·  [color=#94a3b8]W grze: %d/%d[/color]" % [
			int(s.get("tick", 0)), alive_count, players.size()])
	else:
		var last_tick := int(frames[-1]["tick"]) if not frames.is_empty() else int(s.get("tick", 0))
		lines.append("[b]Krok: %d / %d[/b]  ·  [color=#94a3b8]W grze: %d/%d[/color]" % [
			int(s.get("tick", 0)), last_tick, alive_count, players.size()])

	var prev_alive := false
	for i in range(players.size()):
		var p: Dictionary = players[i]
		var pid := int(p.get("id", i))
		var key := str(pid)
		var is_alive: bool = p.get("alive", false)
		var hex_col: String = PLAYER_HEX[pid % PLAYER_HEX.size()]
		var mark_ch := "ABCD"[pid] if pid < 4 else str(pid + 1)
		var p_name: String = p.get("name", "")

		if i > 0 and (is_alive or prev_alive):
			lines.append("")
		prev_alive = is_alive

		if not is_alive:
			lines.append("[color=#%s][b]Gracz %s[/b][/color] (%s) — [color=#64748b]wyeliminowany[/color]" % [
				hex_col, mark_ch, p_name])
			continue

		var status_str := "[color=#4ade80]żyje[/color]"
		if p.get("stunned", false):
			status_str = "[color=#f87171][b]ogłuszony[/b][/color]"

		var family := ""
		if families.has(key):
			family = " [%s]" % FAMILY_NAMES.get(str(families[key]), str(families[key]))

		lines.append("[color=#%s][b]Gracz %s[/b][/color] (%s)%s — %s" % [
			hex_col, mark_ch, p_name, family, status_str])

		var details := PackedStringArray()
		if actions.has(key):
			details.append("akcja: [b]%s[/b]" % _format_action(str(actions[key])))
		if modes.has(key):
			details.append("tryb: [color=#e2e8f0]%s[/color]" % MODE_NAMES.get(str(modes[key]), str(modes[key])))
		if not details.is_empty():
			lines.append("  " + "  ·  ".join(details))

		if p.has("stats"):
			lines.append(_format_stats(p["stats"]))

		if show_dev_stats:
			if rationales.has(key) and str(rationales[key]) != "":
				lines.append("  decyzja: [color=#94a3b8][i]%s[/i][/color]" % str(rationales[key]))
			if values.has(key) and not (values[key] as Dictionary).is_empty():
				var label := "oceny Q" if str(families.get(key, "")) == "rl" else "oceny"
				lines.append("  %s: %s" % [label, _format_values(values[key])])
			if compute.has(key):
				lines.append("  zasoby: " + _format_compute(compute[key]))

	var bombs: Array = s.get("bombs", [])
	if not bombs.is_empty():
		lines.append("")
		var b_items := PackedStringArray()
		for b in bombs:
			var moving := absf(float(b.get("vx", 0.0))) + absf(float(b.get("vy", 0.0))) > 0.0
			var owner_id := int(b.get("owner", -1))
			var owner_mark := "ABCD"[owner_id] if owner_id >= 0 and owner_id < 4 else str(owner_id + 1)
			var owner_hex: String = PLAYER_HEX[owner_id % PLAYER_HEX.size()] if owner_id >= 0 else "ffffff"
			var suffix := " (ślizg)" if moving else ""
			b_items.append("[color=#%s]%s[/color]:%d%s" % [owner_hex, owner_mark, int(b.get("timer", 0)), suffix])
		lines.append("Bomby: " + "  ".join(b_items))

	if s.get("done", false):
		lines.append("")
		var winner := int(s["winner"]) if s.get("winner") != null else -1
		if winner >= 0 and winner < players.size():
			var winner_name: String = players[winner].get("name", "")
			var mark := "ABCD"[winner] if winner < 4 else str(winner + 1)
			var win_hex: String = PLAYER_HEX[winner % PLAYER_HEX.size()]
			lines.append("[color=#ffd166]★[/color] [color=#%s][b]Zwycięzca: Gracz %s (%s)![/b][/color]" % [
				win_hex, mark, winner_name])
		else:
			lines.append("[color=#ffd166][b]★ Remis![/b][/color]")

		if show_dev_stats and _last_compute_totals.size() > 0:
			lines.append("")
			lines.append("[b]Koszty decyzji (podsumowanie meczu):[/b]")
			for tot in _last_compute_totals:
				lines.append("  %s [%s]: śr. %.2f ms, ops śr. %.1f, RSS śr. %.0f KiB" % [
					str(tot.get("name", "?")),
					FAMILY_NAMES.get(str(tot.get("family", "")), str(tot.get("family", "?"))),
					float(tot.get("wall_ms_mean", 0.0)),
					float(tot.get("ops_mean", 0.0)),
					float(tot.get("rss_kb_mean", 0.0)),
				])

	info_label.text = "\n".join(lines)


# --- budowa interfejsu ---

func _build_ui() -> void:
	var ui_theme := Theme.new()
	ui_theme.default_font_size = 17
	theme = ui_theme

	var background := ColorRect.new()
	background.color = Color("161920")
	background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(background)

	var root := HBoxContainer.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(root)

	board_area = Control.new()
	board_area.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	board_area.size_flags_vertical = Control.SIZE_EXPAND_FILL
	board_area.clip_contents = true
	board_area.resized.connect(_fit_board)
	root.add_child(board_area)
	board = BoardView.new()
	board_area.add_child(board)

	var panel := PanelContainer.new()
	panel.custom_minimum_size = Vector2(430, 0)
	panel.size_flags_horizontal = Control.SIZE_SHRINK_END
	panel.clip_contents = true
	root.add_child(panel)

	var margin := MarginContainer.new()
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, 16)
	panel.add_child(margin)

	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 10)
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.size_flags_vertical = Control.SIZE_EXPAND_FILL
	margin.add_child(box)

	title_label = Label.new()
	title_label.add_theme_font_size_override("font_size", 22)
	title_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	title_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.add_child(title_label)
	if live:
		title_label.text = "Przygotowanie planszy..."
	else:
		var meta: Dictionary = AppState.replay.get("meta", {})
		var rplayers: Variant = meta.get("players")
		if rplayers is Array and (rplayers as Array).size() >= 2:
			var rnames := PackedStringArray()
			for n in rplayers:
				rnames.append(str(n))
			title_label.text = "Powtórka: " + " vs ".join(rnames)
		else:
			title_label.text = "Powtórka: %s vs %s" % [meta.get("p1", "?"), meta.get("p2", "?")]

	var info_scroll := ScrollContainer.new()
	info_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	info_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	info_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	info_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	box.add_child(info_scroll)

	info_label = RichTextLabel.new()
	info_label.bbcode_enabled = true
	info_label.fit_content = true
	info_label.scroll_active = false
	info_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	info_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	info_label.add_theme_font_size_override("normal_font_size", 14)
	info_label.add_theme_font_size_override("bold_font_size", 14)
	info_label.add_theme_font_size_override("italics_font_size", 13)
	info_label.add_theme_font_size_override("mono_font_size", 13)
	info_label.add_theme_font_size_override("bold_italics_font_size", 13)
	info_scroll.add_child(info_label)

	slider = HSlider.new()
	slider.min_value = 0
	slider.step = 1
	slider.focus_mode = Control.FOCUS_NONE
	slider.value_changed.connect(_on_slider)
	slider.visible = not live
	box.add_child(slider)

	var controls := HBoxContainer.new()
	controls.add_theme_constant_override("separation", 6)
	box.add_child(controls)
	pause_button = _button("Pauza", _toggle_pause, controls)
	if not live:
		_button("< Krok", func() -> void: _step(-1), controls)
	if not realtime:
		_button("Krok >", func() -> void: _step(1), controls)
		_button("-", func() -> void: _change_speed(-1), controls)
	speed_label = Label.new()
	controls.add_child(speed_label)
	if not realtime:
		_button("+", func() -> void: _change_speed(1), controls)

	var overlays := HBoxContainer.new()
	overlays.add_theme_constant_override("separation", 12)
	box.add_child(overlays)
	danger_check = _check("Zagrożenia [1]", board.show_danger, func(on: bool) -> void: _set_overlay("danger", on), overlays)
	plans_check = _check("Plany AI [2]", board.show_plans, func(on: bool) -> void: _set_overlay("plans", on), overlays)

	help_label = Label.new()
	help_label.text = "Spacja: pauza   strzałki: krok   +/-: prędkość\n1/2: nakładki   Esc: menu"
	help_label.add_theme_color_override("font_color", Color(0.72, 0.76, 0.82))
	help_label.add_theme_font_size_override("font_size", 13)
	help_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	help_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.add_child(help_label)

	var bottom_btns := HBoxContainer.new()
	bottom_btns.add_theme_constant_override("separation", 10)
	box.add_child(bottom_btns)
	rematch_button = _button("Zagraj ponownie (R)" if live else "Od początku (R)", _on_rematch, bottom_btns)
	rematch_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var menu_btn := _button("Powrót do menu (Esc)", _back, bottom_btns)
	menu_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL


func _button(text: String, callback: Callable, parent: Control) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(0, 34)
	b.focus_mode = Control.FOCUS_NONE
	b.pressed.connect(callback)
	parent.add_child(b)
	return b


func _check(text: String, value: bool, callback: Callable, parent: Control) -> CheckBox:
	var c := CheckBox.new()
	c.text = text
	c.button_pressed = value
	c.focus_mode = Control.FOCUS_NONE
	c.toggled.connect(callback)
	parent.add_child(c)
	return c


func _fit_board() -> void:
	if board == null or board_area == null:
		return
	var dims := Vector2(board.board_size())
	if dims.x <= 0 or dims.y <= 0:
		return
	var area := board_area.size
	var cell := floorf(minf((area.x - 32.0) / dims.x, (area.y - 32.0) / dims.y))
	var new_cell := maxf(cell, 8.0)
	var new_pos := ((area - dims * new_cell) / 2.0).floor()
	if is_equal_approx(board.cell, new_cell) and board.position.is_equal_approx(new_pos):
		return
	board.cell = new_cell
	board.position = new_pos
	board.queue_redraw()
	board.refresh_static()
