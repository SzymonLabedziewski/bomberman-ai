extends Control
## Menu główne: lewa kolumna = ustawienia, prawa = podgląd + Start, opcjonalnie developer.
## Tryb gry (czas rzeczywisty / klasyczny) przełącza widoczne sekcje, żeby nie mieszać opcji.
## Ustawienia zapisują się w AppState i user://settings.json.

const ENGINES := [
	["realtime", "Czas rzeczywisty", "Płynny ruch 60 Hz — do grania"],
	["classic", "Klasyczny", "Tury jak w eksperymentach i Q-learningu"],
]
const FLOORS := [
	["grass", "Trawa", Color("3d7a4a"), "Normalny chód"],
	["ice", "Lód", Color("3a7a96"), "Ślizgasz się"],
	["sand", "Piasek", Color("8a7340"), "Wolniej, słabe kopnięcie"],
	["mixed", "Mieszana", Color("5a6a58"), "Losowe plamy lodu i piasku"],
]
const POWERUP_KINDS := [
	["bomb_up", "Dodatkowa bomba"],
	["fire_up", "Większy zasięg"],
	["speed_up", "Szybszy chód"],
	["kick", "Kopanie bomb"],
	["throw", "Rzut bombą"],
]
const FLOOR_PREVIEW := {"i": Color("2f5a73"), "s": Color("6b5b34")}
const COL_BG := Color("0e1218")
const COL_CARD := Color("161b24")
const COL_CARD_EDGE := Color("2a3344")
const COL_ACCENT := Color("e8a838")
const COL_MUTED := Color("8a93a5")
const COL_TEXT := Color("e8eef6")
const COL_START := Color("2f9e5f")
const FALLBACK_BOTS := ["random", "randomsafe", "planner", "montecarlo", "qlearner", "pure_ai"]
const FALLBACK_LABELS := {
	"human": "Człowiek", "random": "Random", "randomsafe": "RandomSafe", "planner": "Planner",
	"montecarlo": "MonteCarlo", "qlearner": "Q-Learning (AI)", "pure_ai": "Pure AI (sieć RL)",
}

# -- widżety wspólne i rozgrywki --
var status_label: Label
var server_label: Label
var start_button: Button
var custom_map_button: Button
var reset_map_button: Button
var p1_option: OptionButton   # alias pierwszego slotu (kompatybilność)
var p2_option: OptionButton
var player_options: Array = []      # OptionButton per slot (2–4)
var players_box: VBoxContainer
var add_player_btn: Button
var remove_player_btn: Button
const PLAYER_SLOT_COLORS := [Color("4ea8ff"), Color("ff5d73"), Color("3dcc8a"), Color("e8a838")]
const PLAYER_SLOT_LABELS := ["A · niebieski", "B · czerwony", "C · zielony", "D · żółty"]
var tps_box: SpinBox
var width_box: SpinBox
var height_box: SpinBox
var seed_box: SpinBox
var density_slider: HSlider
var density_value_label: Label
var bomb_timer_box: SpinBox
var bomb_radius_box: SpinBox
var physics_checks := {}
var engine_buttons := {}             # klucz silnika -> Button (przełączniki trybu)
var floor_buttons := {}              # klucz podłoża -> Button
var classic_section: Control         # tempo + fizyka (tylko klasyczny)
var realtime_section: Control        # podłoże + nagrody (tylko realtime)
var powerup_details: Control         # suwak i rodzaje nagród
var powerup_check: CheckBox
var powerup_rate_slider: HSlider
var powerup_rate_label: Label
var powerup_kind_checks := {}
var tps_preset_buttons: Array[Button] = []
var summary_label: Label
var help_label: Label
var _custom_floor: Array = []        # wiersze podłoża ("g", "i", "s") narysowane w edytorze
var _preview_floor: Array = []       # podłoże "mixed" z serwera (do podglądu)
var _floor_req_key := ""
var preview_panel: Control
var preview_label: Label
var preview_sub_label: Label
var _preview_grid: Array = []
var _choices: Array = []
var _updating_ui := false
var _replays_loaded := false

# -- widżety developera --
var dev_column: Control
var dev_toggle: CheckButton
var replay_list: ItemList
var file_dialog: FileDialog

# -- edytor map --
var _custom_walls: Array = []        # lista stringów '#' / '.' (własne ściany użytkownika)
var _editor_panel: Control = null
var _editor_cells: Array = []        # [y][x]: 0=puste, 1=własna ściana
var _editor_width: int = 9
var _editor_height: int = 9
var _editor_valid_label: Label
var _editor_confirm_btn: Button
var _editor_container: Control
var _main_container: Control
var _editor_dragging := false
var _editor_drag_val := 1
var _editor_floor: Array = []        # [y][x]: "g" / "i" / "s"
var _editor_brush := "wall"          # wall | g | i | s
var _brush_buttons := {}


func _ready() -> void:
	_custom_walls = (AppState.live.get("custom_walls", []) as Array).duplicate()
	_custom_floor = (AppState.live.get("custom_floor", []) as Array).duplicate()
	_build_ui()
	Net.connected.connect(_on_connected)
	Net.disconnected.connect(_update_server)
	Net.message.connect(_on_message)
	if Net.is_open():
		_on_connected(Net.hello)
	else:
		_update_server()
	_update_preview()
	if AppState.cli_replay != "":
		_open_replay(AppState.cli_replay)
	elif AppState.cli_results:
		AppState.cli_results = false
		get_tree().change_scene_to_file.call_deferred("res://scenes/Results.tscn")
	elif AppState.cli_live:
		_wait_and_start_live.call_deferred()


func _wait_and_start_live() -> void:
	while not Net.is_open():
		await get_tree().create_timer(0.1).timeout
	_start_live_with(AppState.live)


# --- serwer ---

func _on_connected(_hello: Dictionary) -> void:
	_floor_req_key = ""
	_request_floor_preview()
	_fill_bots()
	_update_server()
	if dev_toggle != null and dev_toggle.button_pressed:
		_request_replays()


func _request_replays() -> void:
	if Net.is_open():
		_replays_loaded = true
		Net.send({"type": "list_replays"})


func _update_server() -> void:
	var online := Net.is_open()
	server_label.text = ("Status serwera: Połączono (%s)" % Net.current_url) if online else \
			("Status serwera: Rozłączono (%s) — uruchom w terminalu: python -m bomberman serve" % Net.current_url)
	server_label.add_theme_color_override("font_color", Color(0.45, 0.88, 0.55) if online else Color(0.95, 0.55, 0.45))
	start_button.disabled = not online


func _on_message(msg: Dictionary) -> void:
	match msg.get("type", ""):
		"replays":
			if replay_list != null:
				replay_list.clear()
				for item in msg["items"]:
					replay_list.add_item(item)
		"replay":
			AppState.set_replay(msg["data"])
			get_tree().change_scene_to_file.call_deferred("res://scenes/Game.tscn")
		"preview_board":
			_preview_floor = msg.get("floor", [])
			if preview_panel != null:
				preview_panel.queue_redraw()
		"error":
			status_label.text = "Błąd serwera: %s" % msg.get("message", "")


func _fill_bots() -> void:
	_updating_ui = true
	var bots: Array = Net.hello.get("bots", FALLBACK_BOTS)
	_choices = ["human"] + bots
	var labels: Dictionary = Net.hello.get("labels", FALLBACK_LABELS)
	AppState._normalize_players()
	var saved: Array = AppState.live.get("players", ["human", "planner"])
	for i in player_options.size():
		var option: OptionButton = player_options[i]
		option.clear()
		for bot in _choices:
			option.add_item(labels.get(bot, bot))
		var want: String = str(saved[i]) if i < saved.size() else "planner"
		option.select(maxi(0, _choices.find(want)))
	_updating_ui = false
	_refresh_player_slot_buttons()


func _player_count() -> int:
	return maxi(2, player_options.size())


func _player_names() -> Array:
	var names: Array = []
	for opt in player_options:
		var ob: OptionButton = opt
		if ob.selected >= 0 and ob.selected < _choices.size():
			names.append(_choices[ob.selected])
		else:
			names.append("planner")
	while names.size() < 2:
		names.append("planner")
	return names


func _spawn_corners(w: int, h: int, n: int) -> Array[Vector2i]:
	var all: Array[Vector2i] = [
		Vector2i(1, 1), Vector2i(w - 2, h - 2), Vector2i(w - 2, 1), Vector2i(1, h - 2)
	]
	var out: Array[Vector2i] = []
	for i in mini(n, all.size()):
		out.append(all[i])
	return out


func _human_count_in_options() -> int:
	var c := 0
	for name in _player_names():
		if name == "human":
			c += 1
	return c


func _add_player_slot_ui(index: int) -> void:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	players_box.add_child(row)
	var mark := Label.new()
	mark.text = PLAYER_SLOT_LABELS[index] if index < PLAYER_SLOT_LABELS.size() else ("Gracz %d" % (index + 1))
	mark.custom_minimum_size = Vector2(120, 0)
	mark.add_theme_color_override("font_color", PLAYER_SLOT_COLORS[index] if index < PLAYER_SLOT_COLORS.size() else COL_TEXT)
	row.add_child(mark)
	var option := OptionButton.new()
	option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	option.custom_minimum_size = Vector2(0, 34)
	option.item_selected.connect(func(_i: int) -> void: _on_player_slot_changed(option))
	row.add_child(option)
	player_options.append(option)
	if index == 0:
		p1_option = option
	elif index == 1:
		p2_option = option


func _on_player_slot_changed(option: OptionButton) -> void:
	if _updating_ui:
		return
	if option.selected >= 0 and option.selected < _choices.size() and _choices[option.selected] == "human":
		if _human_count_in_options() > 2:
			status_label.text = "Maksymalnie 2 ludzi w jednej rozgrywce."
			# cofnij na planner
			var planner_idx := _choices.find("planner")
			option.select(planner_idx if planner_idx >= 0 else 0)
	_sync_state_from_ui()
	_update_summary()
	_update_preview()


func _on_add_player() -> void:
	if player_options.size() >= 4:
		return
	_add_player_slot_ui(player_options.size())
	_fill_bots()
	_sync_state_from_ui()
	_update_preview()
	_refresh_player_slot_buttons()


func _on_remove_player() -> void:
	if player_options.size() <= 2:
		return
	var last: OptionButton = player_options.pop_back()
	var row := last.get_parent()
	if row != null:
		row.queue_free()
	if player_options.size() >= 1:
		p1_option = player_options[0]
	if player_options.size() >= 2:
		p2_option = player_options[1]
	_sync_state_from_ui()
	_update_preview()
	_refresh_player_slot_buttons()


func _refresh_player_slot_buttons() -> void:
	if add_player_btn != null:
		add_player_btn.disabled = player_options.size() >= 4
	if remove_player_btn != null:
		remove_player_btn.disabled = player_options.size() <= 2


func _collect_current_settings() -> Dictionary:
	var physics := {}
	for key in physics_checks:
		physics[key] = physics_checks[key].button_pressed
	var names := _player_names()
	return {
		"p1": names[0],
		"p2": names[1],
		"players": names.duplicate(),
		"seed": int(seed_box.value),
		"tps": float(tps_box.value),
		"physics": physics,
		"width": int(width_box.value),
		"height": int(height_box.value),
		"box_density": snappedf(density_slider.value / 100.0, 0.01),
		"bomb_timer": int(bomb_timer_box.value),
		"bomb_radius": int(bomb_radius_box.value),
		"custom_walls": _custom_walls.duplicate(),
		"custom_grid": _preview_grid.duplicate(),
		"engine": _engine_key(),
		"floor": _floor_key(),
		"custom_floor": _active_custom_floor(),
		"powerups": _collect_powerups(),
	}


func _engine_key() -> String:
	for key in engine_buttons:
		if engine_buttons[key].button_pressed:
			return key
	return str(AppState.live.get("engine", "realtime"))


func _floor_key() -> String:
	for key in floor_buttons:
		if floor_buttons[key].button_pressed:
			return key
	return str(AppState.live.get("floor", "grass"))


func _has_active_custom_floor(w: int, h: int) -> bool:
	if _custom_floor.size() != h or h == 0:
		return false
	for row in _custom_floor:
		if (row as String).length() != w:
			return false
	return true


func _active_custom_floor() -> Array:
	if width_box == null or height_box == null:
		return []
	if _has_active_custom_floor(int(width_box.value), int(height_box.value)):
		return _custom_floor.duplicate()
	return []


func _collect_powerups() -> Dictionary:
	var kinds: Array = []
	for key in powerup_kind_checks:
		if powerup_kind_checks[key].button_pressed:
			kinds.append(key)
	if powerup_check == null:
		return AppState.live.get("powerups", {}).duplicate(true)
	return {
		"enabled": powerup_check.button_pressed,
		"rate": snappedf(powerup_rate_slider.value / 100.0, 0.01),
		"kinds": kinds,
	}


## Pokazuje sekcje zależne od trybu: tempo/fizyka w klasycznym, podłoże/nagrody w czasie rzeczywistym.
func _apply_engine_state() -> void:
	if engine_buttons.is_empty():
		return
	var rt := _engine_key() == "realtime"
	if classic_section != null:
		classic_section.visible = not rt
	if realtime_section != null:
		realtime_section.visible = rt
	_apply_powerup_state()
	_update_summary()
	_update_help()
	_request_floor_preview()


func _apply_powerup_state() -> void:
	if powerup_details == null or powerup_check == null:
		return
	var on := powerup_check.button_pressed and _engine_key() == "realtime"
	powerup_details.modulate = Color(1, 1, 1, 1.0 if on else 0.45)
	powerup_rate_slider.editable = on
	for key in powerup_kind_checks:
		powerup_kind_checks[key].disabled = not on
	_apply_radius_rule()


func _update_summary() -> void:
	if summary_label == null or player_options.is_empty():
		return
	var parts: PackedStringArray = []
	for opt in player_options:
		var ob: OptionButton = opt
		parts.append(ob.get_item_text(ob.selected) if ob.selected >= 0 else "?")
	var mode := "czas rzeczywisty" if _engine_key() == "realtime" else "klasyczny"
	var board := "%d×%d" % [int(width_box.value), int(height_box.value)]
	var extras: PackedStringArray = []
	if _engine_key() == "realtime":
		extras.append(_floor_label(_floor_key()))
		if powerup_check.button_pressed:
			extras.append("nagrody %d%%" % int(powerup_rate_slider.value))
	else:
		extras.append("%d ticków/s" % int(tps_box.value))
	summary_label.text = "  vs  ".join(parts) + "\n%s · %s · %s" % [mode, board, " · ".join(extras)]


func _floor_label(key: String) -> String:
	for item in FLOORS:
		if item[0] == key:
			return item[1]
	return key


func _update_help() -> void:
	if help_label == null:
		return
	if _engine_key() == "realtime":
		help_label.text = "Sterowanie: WSAD/strzałki · Spacja = bomba · E/Shift = rzut\nDwóch graczy: A = WSAD+Spacja+E, B = strzałki+Enter+/"
	else:
		help_label.text = "Sterowanie: WSAD/strzałki · Spacja = bomba\nDwóch graczy: A = WSAD+Spacja, B = strzałki+Enter"


## Podłoże "mixed" jest losowane na serwerze z tego samego ziarna co gra, więc podgląd prosimy o nie stamtąd.
func _request_floor_preview() -> void:
	if width_box == null or seed_box == null:
		return
	if _engine_key() != "realtime" or _floor_key() != "mixed" or not Net.is_open():
		return
	var key := "%d:%d:%d" % [int(seed_box.value), int(width_box.value), int(height_box.value)]
	if key == _floor_req_key:
		return
	_floor_req_key = key
	Net.send({"type": "preview_board", "seed": int(seed_box.value), "width": int(width_box.value),
			"height": int(height_box.value), "floor": "mixed", "n_players": _player_count()})


func _sync_state_from_ui() -> void:
	if _updating_ui:
		return
	var settings := _collect_current_settings()
	for k in settings:
		AppState.live[k] = settings[k]
	AppState.dev_mode = dev_toggle.button_pressed
	AppState.save_settings()
	_update_summary()


func _on_start() -> void:
	_update_preview()
	var settings := _collect_current_settings()
	AppState.dev_mode = dev_toggle.button_pressed
	_start_live_with(settings)


func _start_live_with(settings: Dictionary) -> void:
	AppState.start_live(settings)
	get_tree().change_scene_to_file.call_deferred("res://scenes/Game.tscn")


# --- natychmiastowy lokalny podgląd planszy (0 ms opóźnienia, 100% zgodny z grą) ---

func _obstacle_rows(h: int) -> Array[int]:
	var y1: int = int(h / 2) - 1
	if y1 % 2 == 0:
		y1 -= 1
	return [y1, h - 1 - y1]


func _has_active_custom_walls(w: int, h: int) -> bool:
	return _custom_walls.size() == h and (_custom_walls[0] as String).length() == w


func _update_preview() -> void:
	if width_box == null or height_box == null or seed_box == null or density_slider == null:
		return
	var w := int(width_box.value)
	var h := int(height_box.value)
	var density := density_slider.value / 100.0
	var has_custom := _has_active_custom_walls(w, h)
	var mov_obs: bool = physics_checks.has("moving_obstacles") and physics_checks["moving_obstacles"].button_pressed

	var rng := RandomNumberGenerator.new()
	rng.seed = int(seed_box.value) * 7919 + w * 131 + h * 17
	_preview_grid = []

	for y in range(h):
		var row := ""
		var c_row: String = _custom_walls[y] if has_custom else ""
		for x in range(w):
			var is_border := x == 0 or y == 0 or x == w - 1 or y == h - 1
			if is_border:
				row += "#"
			elif has_custom:
				row += "#" if c_row[x] == "#" else "."
			elif x % 2 == 0 and y % 2 == 0:
				row += "#"
			else:
				row += "."
		_preview_grid.append(row)

	var keep_free := {}
	var starts: Array[Vector2i] = _spawn_corners(w, h, _player_count())
	var dirs: Array[Vector2i] = [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
	for s in starts:
		keep_free[s] = true
		for d in dirs:
			keep_free[s + d] = true

	if mov_obs:
		for obs_y in _obstacle_rows(h):
			for x in range(w):
				keep_free[Vector2i(x, obs_y)] = true

	var box_count := 0
	var candidate_cells := 0
	for y in range(1, h - 1):
		for x in range(1, w - 1):
			if (_preview_grid[y] as String)[x] == "." and not keep_free.has(Vector2i(x, y)):
				candidate_cells += 1

	if has_custom:
		# Na własnej mapie (która może być niesymetryczna) losujemy skrzynie na wolnych polach
		for y in range(1, h - 1):
			for x in range(1, w - 1):
				if (_preview_grid[y] as String)[x] != "." or keep_free.has(Vector2i(x, y)):
					continue
				if rng.randf() < density:
					var r1: String = _preview_grid[y]
					_preview_grid[y] = r1.substr(0, x) + "+" + r1.substr(x + 1)
					box_count += 1
	else:
		# Symetryczny układ skrzyń dla obu graczy
		for y in range(1, h - 1):
			for x in range(1, w - 1):
				var i := y * w + x
				var mx := w - 1 - x
				var my := h - 1 - y
				var j := my * w + mx
				if i > j or (_preview_grid[y] as String)[x] != ".":
					continue
				if keep_free.has(Vector2i(x, y)) or keep_free.has(Vector2i(mx, my)):
					continue
				if rng.randf() < density:
					var r1: String = _preview_grid[y]
					_preview_grid[y] = r1.substr(0, x) + "+" + r1.substr(x + 1)
					var r2: String = _preview_grid[my]
					_preview_grid[my] = r2.substr(0, mx) + "+" + r2.substr(mx + 1)
					box_count += (2 if (x != mx or y != my) else 1)

	var marks := "ABCD"
	for i in starts.size():
		var sp: Vector2i = starts[i]
		var row_s: String = _preview_grid[sp.y]
		_preview_grid[sp.y] = row_s.substr(0, sp.x) + marks[i] + row_s.substr(sp.x + 1)

	var pct := int(round((float(box_count) / float(maxi(1, candidate_cells))) * 100.0))
	var mode_prefix := "Własna mapa" if has_custom else "Układ #%d" % int(seed_box.value)
	preview_label.text = "%s: %d skrzyń (%d%% wolnych pól) · %d graczy" % [mode_prefix, box_count, pct, starts.size()]
	if preview_sub_label != null:
		preview_sub_label.text = "Rozmiar %d×%d · Spawny w rogach zależą od liczby graczy" % [w, h]
	if preview_panel != null:
		preview_panel.queue_redraw()
	_sync_state_from_ui()


func _draw_preview() -> void:
	if _preview_grid.size() == 0:
		return
	var h: int = _preview_grid.size()
	var w: int = (_preview_grid[0] as String).length() if h > 0 else 0
	if w == 0:
		return
	var panel_size := preview_panel.size
	var cs := minf(panel_size.x / float(w), panel_size.y / float(h))
	var ox := (panel_size.x - cs * w) * 0.5
	var oy := (panel_size.y - cs * h) * 0.5
	var mov_obs: bool = physics_checks.has("moving_obstacles") and physics_checks["moving_obstacles"].button_pressed
	var obs_rows: Array = _obstacle_rows(h) if mov_obs else []
	var obs_x1 := int(w / 2)
	var obs_x2 := w - 1 - obs_x1
	var floor_rows := _preview_floor_rows(w, h)

	for y in range(h):
		var row: String = _preview_grid[y]
		for x in range(w):
			var rect := Rect2(ox + x * cs + 0.5, oy + y * cs + 0.5, cs - 1.0, cs - 1.0)
			var ch := row[x]
			var color: Color
			if mov_obs and ((y == obs_rows[0] and x == obs_x1) or (y == obs_rows[1] and x == obs_x2)) and ch == ".":
				color = Color("8e44ad")
			else:
				match ch:
					"#":
						color = Color("4b5263")
					"+":
						color = Color("b57937")
					"A":
						color = PLAYER_SLOT_COLORS[0]
					"B":
						color = PLAYER_SLOT_COLORS[1]
					"C":
						color = PLAYER_SLOT_COLORS[2]
					"D":
						color = PLAYER_SLOT_COLORS[3]
					_:
						color = Color("18202c") if (x + y) % 2 == 0 else Color("141a24")
						var fch := _floor_char(floor_rows, x, y)
						if FLOOR_PREVIEW.has(fch):
							color = FLOOR_PREVIEW[fch] if (x + y) % 2 == 0 else (FLOOR_PREVIEW[fch] as Color).darkened(0.12)
			preview_panel.draw_rect(rect, color)


## Podłoże do podglądu planszy: własne (z edytora), jednolity preset albo "mixed" z serwera; puste w trybie klasycznym.
func _preview_floor_rows(w: int, h: int) -> Array:
	if _engine_key() != "realtime":
		return []
	var custom := _active_custom_floor()
	if not custom.is_empty():
		return custom
	var rows: Array = []
	match _floor_key():
		"ice", "sand":
			var ch := "i" if _floor_key() == "ice" else "s"
			for y in h:
				rows.append(ch.repeat(w))
		"mixed":
			if _preview_floor.size() == h and h > 0 and (_preview_floor[0] as String).length() == w:
				rows = _preview_floor
	return rows


func _floor_char(rows: Array, x: int, y: int) -> String:
	if y < rows.size() and x < (rows[y] as String).length():
		return (rows[y] as String)[x]
	return "g"


# --- powtórki i wyniki (sekcja developera) ---

func _on_mock_replay() -> void:
	_open_replay(AppState.MOCK_REPLAY)


func _on_open_file() -> void:
	var replays := ProjectSettings.globalize_path("res://").path_join("../results/replays").simplify_path()
	if DirAccess.dir_exists_absolute(replays):
		file_dialog.current_dir = replays
	file_dialog.popup_centered(Vector2i(900, 600))


func _open_replay(path: String) -> void:
	var error := AppState.load_replay_file(path)
	if error != "":
		status_label.text = error
		return
	get_tree().change_scene_to_file.call_deferred("res://scenes/Game.tscn")


func _open_results() -> void:
	get_tree().change_scene_to_file("res://scenes/Results.tscn")


func _on_server_replay(index: int) -> void:
	Net.send({"type": "get_replay", "name": replay_list.get_item_text(index)})


# --- edytor własnej mapy ---

func _open_editor() -> void:
	_editor_width = int(width_box.value)
	_editor_height = int(height_box.value)
	var reuse := _has_active_custom_walls(_editor_width, _editor_height)
	_editor_cells = []
	for y in range(_editor_height):
		var row: Array = []
		var saved_row: String = _custom_walls[y] if reuse else ""
		for x in range(_editor_width):
			var is_border := x == 0 or y == 0 or x == _editor_width - 1 or y == _editor_height - 1
			if is_border:
				row.append(0)
			elif reuse:
				row.append(1 if saved_row[x] == "#" else 0)
			elif x % 2 == 0 and y % 2 == 0:
				row.append(1)
			else:
				row.append(0)
		_editor_cells.append(row)
	var floor_reuse := _has_active_custom_floor(_editor_width, _editor_height)
	_editor_floor = []
	for y in range(_editor_height):
		var frow: Array = []
		for x in range(_editor_width):
			frow.append((_custom_floor[y] as String)[x] if floor_reuse else "g")
		_editor_floor.append(frow)
	_editor_brush = "wall"
	_main_container.visible = false
	_build_editor_ui()
	_editor_container.visible = true
	_validate_editor()


func _build_editor_ui() -> void:
	for child in _editor_container.get_children():
		child.queue_free()

	var bg := ColorRect.new()
	bg.color = Color("12151e")
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_editor_container.add_child(bg)

	var outer := VBoxContainer.new()
	outer.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	outer.add_theme_constant_override("separation", 12)
	outer.alignment = BoxContainer.ALIGNMENT_CENTER
	_editor_container.add_child(outer)

	var title := Label.new()
	title.text = "Edytor własnej mapy (%d × %d)" % [_editor_width, _editor_height]
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_font_size_override("font_size", 28)
	outer.add_child(title)

	var tip := Label.new()
	tip.text = "Kliknij (lub przeciągnij), aby dodać/usunąć ścianę. Zablokowane: obramowanie i starty graczy (zależnie od liczby slotów).\nSkrzynie rozmieszczą się same na wolnych polach."
	tip.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	tip.add_theme_color_override("font_color", Color(0.72, 0.78, 0.86))
	outer.add_child(tip)

	# Pędzel: ściany albo podłoże (podłoże działa w trybie czasu rzeczywistego)
	var brush_row := HBoxContainer.new()
	brush_row.alignment = BoxContainer.ALIGNMENT_CENTER
	brush_row.add_theme_constant_override("separation", 8)
	outer.add_child(brush_row)
	var brush_label := Label.new()
	brush_label.text = "Pędzel:"
	brush_row.add_child(brush_label)
	var brush_group := ButtonGroup.new()
	_brush_buttons = {}
	for item in [["wall", "Ściana"], ["g", "Trawa"], ["i", "Lód"], ["s", "Piasek"]]:
		var bb := Button.new()
		bb.text = item[1]
		bb.toggle_mode = true
		bb.button_group = brush_group
		bb.custom_minimum_size = Vector2(90, 30)
		bb.button_pressed = item[0] == _editor_brush
		var brush_key: String = item[0]
		bb.pressed.connect(func() -> void: _editor_brush = brush_key)
		brush_row.add_child(bb)
		_brush_buttons[item[0]] = bb

	var center := CenterContainer.new()
	outer.add_child(center)

	_editor_panel = Control.new()
	var cell_size := mini(44, int(480.0 / float(maxi(_editor_width, _editor_height))))
	_editor_panel.custom_minimum_size = Vector2(_editor_width * cell_size, _editor_height * cell_size)
	_editor_panel.draw.connect(_draw_editor)
	_editor_panel.gui_input.connect(_editor_input)
	center.add_child(_editor_panel)

	_editor_valid_label = Label.new()
	_editor_valid_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_editor_valid_label.add_theme_font_size_override("font_size", 17)
	outer.add_child(_editor_valid_label)

	var buttons := HBoxContainer.new()
	buttons.alignment = BoxContainer.ALIGNMENT_CENTER
	buttons.add_theme_constant_override("separation", 12)
	outer.add_child(buttons)

	_button("Pusta arena (usuń ściany)", _editor_clear, buttons)
	_button("Klasyczne filary", _editor_default_pillars, buttons)
	_button("Losuj ściany", _editor_random, buttons)
	_button("Wyczyść podłoże", _editor_clear_floor, buttons)
	_editor_confirm_btn = _button("Zatwierdź własną mapę", _editor_confirm, buttons)
	_style_primary_button(_editor_confirm_btn, Color("236938"))
	_button("Anuluj", _editor_cancel, buttons)


func _draw_editor() -> void:
	if _editor_panel == null:
		return
	var w: int = _editor_width
	var h: int = _editor_height
	var cs := _editor_panel.size.x / float(w)
	var keep := _editor_keep_free()
	for y in range(h):
		for x in range(w):
			var rect := Rect2(x * cs + 1, y * cs + 1, cs - 2, cs - 2)
			var is_border: bool = x == 0 or y == 0 or x == w - 1 or y == h - 1
			var spawn_i := -1
			var starts := _spawn_corners(w, h, _player_count())
			for si in starts.size():
				if starts[si].x == x and starts[si].y == y:
					spawn_i = si
					break
			var color: Color
			if is_border:
				color = Color("3e4452")
			elif spawn_i >= 0:
				color = PLAYER_SLOT_COLORS[spawn_i]
			elif _editor_cells[y][x] == 1:
				color = Color("8c96a8")
			elif Vector2i(x, y) in keep:
				color = Color("1d283a")
			else:
				color = Color("161b24")
			var fch: String = _editor_floor[y][x] if y < _editor_floor.size() else "g"
			if not is_border and spawn_i < 0 and _editor_cells[y][x] == 0 and FLOOR_PREVIEW.has(fch):
				color = FLOOR_PREVIEW[fch]
			_editor_panel.draw_rect(rect, color)


func _editor_cell_coords(pos: Vector2) -> Vector2i:
	var cs := _editor_panel.size.x / float(_editor_width)
	return Vector2i(int(pos.x / cs), int(pos.y / cs))


func _editor_is_editable(gx: int, gy: int) -> bool:
	if gx <= 0 or gx >= _editor_width - 1 or gy <= 0 or gy >= _editor_height - 1:
		return false
	if Vector2i(gx, gy) in _editor_keep_free():
		return false
	return true


func _editor_in_interior(gx: int, gy: int) -> bool:
	return gx > 0 and gx < _editor_width - 1 and gy > 0 and gy < _editor_height - 1


func _editor_apply_at(pos: Vector2, val: int) -> void:
	var cell := _editor_cell_coords(pos)
	if _editor_brush != "wall":
		if not _editor_in_interior(cell.x, cell.y):
			return
		var ch := "g" if val == 0 else _editor_brush
		if _editor_floor[cell.y][cell.x] != ch:
			_editor_floor[cell.y][cell.x] = ch
			_editor_panel.queue_redraw()
		return
	if not _editor_is_editable(cell.x, cell.y):
		return
	if _editor_cells[cell.y][cell.x] != val:
		_editor_cells[cell.y][cell.x] = val
		_editor_panel.queue_redraw()
		_validate_editor()


func _editor_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_LEFT or mb.button_index == MOUSE_BUTTON_RIGHT:
			if mb.pressed:
				var cell := _editor_cell_coords(mb.position)
				if _editor_brush != "wall":
					if not _editor_in_interior(cell.x, cell.y):
						return
					_editor_dragging = true
					_editor_drag_val = 0 if mb.button_index == MOUSE_BUTTON_RIGHT else 1
					_editor_apply_at(mb.position, _editor_drag_val)
					return
				if not _editor_is_editable(cell.x, cell.y):
					return
				_editor_dragging = true
				if mb.button_index == MOUSE_BUTTON_RIGHT:
					_editor_drag_val = 0
				else:
					# Kliknięcie LPM przełącza: puste -> ściana (1), ściana -> puste (0)
					_editor_drag_val = 0 if _editor_cells[cell.y][cell.x] == 1 else 1
				_editor_apply_at(mb.position, _editor_drag_val)
			else:
				_editor_dragging = false
	elif event is InputEventMouseMotion and _editor_dragging:
		var mm := event as InputEventMouseMotion
		_editor_apply_at(mm.position, _editor_drag_val)


func _editor_keep_free() -> Array[Vector2i]:
	var positions: Array[Vector2i] = []
	var starts: Array[Vector2i] = _spawn_corners(_editor_width, _editor_height, _player_count())
	var dirs: Array[Vector2i] = [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
	for s: Vector2i in starts:
		positions.append(s)
		for d: Vector2i in dirs:
			var n: Vector2i = s + d
			if n.x > 0 and n.x < _editor_width - 1 and n.y > 0 and n.y < _editor_height - 1:
				positions.append(n)
	return positions


func _validate_editor() -> void:
	var w: int = _editor_width
	var h: int = _editor_height
	var starts: Array[Vector2i] = _spawn_corners(w, h, _player_count())
	var visited := {}
	var queue: Array[Vector2i] = [starts[0]]
	var dirs: Array[Vector2i] = [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]
	visited[starts[0]] = true
	var custom_count := 0
	for y in range(1, h - 1):
		for x in range(1, w - 1):
			if _editor_cells[y][x] == 1:
				custom_count += 1
	while queue.size() > 0:
		var pos: Vector2i = queue.pop_front()
		for d: Vector2i in dirs:
			var n: Vector2i = pos + d
			if n.x > 0 and n.x < w - 1 and n.y > 0 and n.y < h - 1 and not visited.has(n):
				if _editor_cells[n.y][n.x] == 0:
					visited[n] = true
					queue.append(n)
	var missing: PackedStringArray = []
	var marks := "ABCD"
	for i in starts.size():
		if not visited.has(starts[i]):
			missing.append(marks[i])
	if missing.is_empty():
		_editor_valid_label.text = "Mapa grywalna — wszystkie starty połączone (%d graczy, ściany: %d)" % [starts.size(), custom_count]
		_editor_valid_label.add_theme_color_override("font_color", Color(0.45, 0.88, 0.55))
		if _editor_confirm_btn != null:
			_editor_confirm_btn.disabled = false
	else:
		_editor_valid_label.text = "Brak przejścia do startów: %s. Usuń blokujące ściany." % ", ".join(missing)
		_editor_valid_label.add_theme_color_override("font_color", Color(0.95, 0.45, 0.45))
		if _editor_confirm_btn != null:
			_editor_confirm_btn.disabled = true


func _editor_clear() -> void:
	for y in range(_editor_height):
		for x in range(_editor_width):
			_editor_cells[y][x] = 0
	_editor_panel.queue_redraw()
	_validate_editor()


func _editor_clear_floor() -> void:
	for y in range(_editor_height):
		for x in range(_editor_width):
			_editor_floor[y][x] = "g"
	_editor_panel.queue_redraw()


func _editor_default_pillars() -> void:
	for y in range(_editor_height):
		for x in range(_editor_width):
			var is_inner := x > 0 and x < _editor_width - 1 and y > 0 and y < _editor_height - 1
			_editor_cells[y][x] = 1 if (is_inner and x % 2 == 0 and y % 2 == 0) else 0
	_editor_panel.queue_redraw()
	_validate_editor()


func _editor_random() -> void:
	_editor_clear()
	var keep: Array[Vector2i] = _editor_keep_free()
	for y in range(1, _editor_height - 1):
		for x in range(1, _editor_width - 1):
			var i := y * _editor_width + x
			var mx := _editor_width - 1 - x
			var my := _editor_height - 1 - y
			var j := my * _editor_width + mx
			if i > j:
				continue
			if Vector2i(x, y) in keep or Vector2i(mx, my) in keep:
				continue
			if randf() < 0.22:
				_editor_cells[y][x] = 1
				_editor_cells[my][mx] = 1
	_editor_panel.queue_redraw()
	_validate_editor()


func _editor_confirm() -> void:
	var w: int = _editor_width
	var h: int = _editor_height
	_custom_walls = []
	for y in range(h):
		var row := ""
		for x in range(w):
			var is_border: bool = x == 0 or y == 0 or x == w - 1 or y == h - 1
			if is_border or _editor_cells[y][x] == 1:
				row += "#"
			else:
				row += "."
		_custom_walls.append(row)
	var any_floor := false
	var floor_rows: Array = []
	for y in range(h):
		var frow := ""
		for x in range(w):
			var fch: String = _editor_floor[y][x]
			var border: bool = x == 0 or y == 0 or x == w - 1 or y == h - 1
			if border:
				fch = "g"
			if fch != "g":
				any_floor = true
			frow += fch
		floor_rows.append(frow)
	_custom_floor = floor_rows if any_floor else []
	_editor_container.visible = false
	_main_container.visible = true
	_update_custom_map_button()
	_update_preview()
	status_label.text = "Zapisano własną mapę (%d×%d)" % [w, h]
	status_label.add_theme_color_override("font_color", Color(0.45, 0.88, 0.55))


func _editor_cancel() -> void:
	_editor_container.visible = false
	_main_container.visible = true


func _reset_custom_map() -> void:
	_custom_walls = []
	_custom_floor = []
	_update_custom_map_button()
	_update_preview()
	status_label.text = "Zresetowano mapę do standardowej siatki."


func _update_custom_map_button() -> void:
	if custom_map_button == null:
		return
	var w := int(width_box.value)
	var h := int(height_box.value)
	var active := _has_active_custom_walls(w, h) or _has_active_custom_floor(w, h)
	if active:
		custom_map_button.text = "Edytuj własną mapę (aktywna %d×%d)" % [w, h]
		custom_map_button.add_theme_color_override("font_color", Color(0.95, 0.82, 0.35))
	else:
		custom_map_button.text = "Zbuduj własną mapę (dodaj ściany)"
		custom_map_button.remove_theme_color_override("font_color")
	if reset_map_button != null:
		reset_map_button.visible = active


# --- budowa nowoczesnego interfejsu użytkownika ---

func _build_ui() -> void:
	_updating_ui = true
	var ui_theme := Theme.new()
	ui_theme.default_font_size = 14
	theme = ui_theme

	var bg := ColorRect.new()
	bg.color = COL_BG
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(bg)

	_editor_container = Control.new()
	_editor_container.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_editor_container.visible = false
	add_child(_editor_container)

	# Główny układ: nagłówek + (przewijane ustawienia | przyklejony podgląd) + status.
	# Prawa kolumna NIE jest w ScrollContainer, więc zostaje w polu widzenia przy zmianie mapy.
	var main_root := MarginContainer.new()
	main_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for side in ["left", "right", "top", "bottom"]:
		main_root.add_theme_constant_override("margin_" + side, 20)
	add_child(main_root)
	_main_container = main_root

	var outer := VBoxContainer.new()
	outer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	outer.size_flags_vertical = Control.SIZE_EXPAND_FILL
	outer.add_theme_constant_override("separation", 12)
	main_root.add_child(outer)

	# --- nagłówek ---
	var top_bar := HBoxContainer.new()
	top_bar.add_theme_constant_override("separation", 24)
	outer.add_child(top_bar)

	var title_box := VBoxContainer.new()
	title_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top_bar.add_child(title_box)
	var title := Label.new()
	title.text = "Bomberman AI"
	title.add_theme_font_size_override("font_size", 32)
	title.add_theme_color_override("font_color", COL_TEXT)
	title_box.add_child(title)
	var subtitle := Label.new()
	subtitle.text = "Ustawienia po lewej · podgląd i Start zawsze widoczne po prawej"
	subtitle.add_theme_font_size_override("font_size", 13)
	subtitle.add_theme_color_override("font_color", COL_MUTED)
	title_box.add_child(subtitle)

	var right_header := VBoxContainer.new()
	right_header.alignment = BoxContainer.ALIGNMENT_CENTER
	top_bar.add_child(right_header)
	dev_toggle = CheckButton.new()
	dev_toggle.text = "Tryb developera"
	dev_toggle.button_pressed = AppState.dev_mode
	dev_toggle.toggled.connect(_on_dev_toggled)
	right_header.add_child(dev_toggle)
	server_label = Label.new()
	server_label.add_theme_font_size_override("font_size", 12)
	right_header.add_child(server_label)

	# --- ciało: przewijane ustawienia | przyklejony podgląd | developer ---
	var columns := HBoxContainer.new()
	columns.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	columns.size_flags_vertical = Control.SIZE_EXPAND_FILL
	columns.add_theme_constant_override("separation", 16)
	outer.add_child(columns)

	var left_scroll := ScrollContainer.new()
	left_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	columns.add_child(left_scroll)

	var left := VBoxContainer.new()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left.custom_minimum_size = Vector2(480, 0)
	left.add_theme_constant_override("separation", 10)
	left_scroll.add_child(left)

	var right_wrap := ScrollContainer.new()
	right_wrap.custom_minimum_size = Vector2(340, 0)
	right_wrap.size_flags_vertical = Control.SIZE_EXPAND_FILL
	right_wrap.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	columns.add_child(right_wrap)

	var right := VBoxContainer.new()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right.add_theme_constant_override("separation", 10)
	right_wrap.add_child(right)

	dev_column = VBoxContainer.new()
	dev_column.custom_minimum_size = Vector2(280, 0)
	dev_column.size_flags_vertical = Control.SIZE_EXPAND_FILL
	dev_column.add_theme_constant_override("separation", 10)
	columns.add_child(dev_column)

	# ===== GRACZE (2–4 sloty, max 2 ludzi) =====
	var card_players := _card("Gracze (2–4, max 2 ludzi)", left)
	players_box = VBoxContainer.new()
	players_box.add_theme_constant_override("separation", 8)
	card_players.add_child(players_box)
	player_options.clear()
	AppState._normalize_players()
	var initial_n: int = mini(4, maxi(2, (AppState.live.get("players", ["human", "planner"]) as Array).size()))
	for i in initial_n:
		_add_player_slot_ui(i)
	var slot_btns := HBoxContainer.new()
	slot_btns.add_theme_constant_override("separation", 8)
	card_players.add_child(slot_btns)
	add_player_btn = _small_button("Dodaj gracza", _on_add_player, slot_btns)
	remove_player_btn = _small_button("Usuń gracza", _on_remove_player, slot_btns)
	_refresh_player_slot_buttons()

	# ===== TRYB GRY =====
	var card_mode := _card("Tryb gry", left)
	var mode_row := HBoxContainer.new()
	mode_row.add_theme_constant_override("separation", 8)
	card_mode.add_child(mode_row)
	var mode_group := ButtonGroup.new()
	var saved_engine := str(AppState.live.get("engine", "realtime"))
	for item in ENGINES:
		var mb := Button.new()
		mb.text = item[1]
		mb.toggle_mode = true
		mb.button_group = mode_group
		mb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		mb.custom_minimum_size = Vector2(0, 40)
		mb.button_pressed = item[0] == saved_engine
		mb.tooltip_text = item[2]
		_style_toggle_button(mb, COL_ACCENT)
		var eng_key: String = item[0]
		mb.pressed.connect(func() -> void:
			_apply_engine_state()
			_sync_state_from_ui()
			_update_preview()
		)
		mode_row.add_child(mb)
		engine_buttons[eng_key] = mb
	if not engine_buttons.values().any(func(b: Button) -> bool: return b.button_pressed):
		engine_buttons["realtime"].button_pressed = true
	var mode_hint := Label.new()
	mode_hint.text = "Czas rzeczywisty = płynne granie. Klasyczny = tury do eksperymentów."
	mode_hint.add_theme_font_size_override("font_size", 12)
	mode_hint.add_theme_color_override("font_color", COL_MUTED)
	mode_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_mode.add_child(mode_hint)

	# ===== KLASYCZNY: tempo + fizyka =====
	classic_section = VBoxContainer.new()
	classic_section.add_theme_constant_override("separation", 10)
	left.add_child(classic_section)

	var card_tempo := _card("Tempo rozgrywki", classic_section)
	var tps_row := HBoxContainer.new()
	tps_row.add_theme_constant_override("separation", 10)
	card_tempo.add_child(tps_row)
	tps_box = _spin("Ticki na sekundę", 1, 30, float(AppState.live.get("tps", 6.0)), tps_row)
	tps_box.value_changed.connect(func(_v: float) -> void:
		_sync_state_from_ui()
		_update_summary()
	)
	var speed_btns := HBoxContainer.new()
	speed_btns.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	speed_btns.size_flags_vertical = Control.SIZE_SHRINK_END
	speed_btns.add_theme_constant_override("separation", 6)
	tps_row.add_child(speed_btns)
	for preset in [["Wolno", 4.0], ["Standard", 6.0], ["Szybko", 10.0], ["Turbo", 20.0]]:
		var sb := _small_button(preset[0], func() -> void: tps_box.value = preset[1], speed_btns)
		sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tps_preset_buttons.append(sb)

	var card_phys := _card("Fizyka (tryb klasyczny)", classic_section)
	var phys_row := HFlowContainer.new()
	phys_row.add_theme_constant_override("h_separation", 16)
	phys_row.add_theme_constant_override("v_separation", 4)
	card_phys.add_child(phys_row)
	var saved_phys: Dictionary = AppState.live.get("physics", {})
	for item in [["kick", "Kopanie bomb"], ["knockback", "Odrzut od wybuchu"], ["moving_obstacles", "Ruchome przeszkody"]]:
		var check := CheckBox.new()
		check.text = item[1]
		check.button_pressed = bool(saved_phys.get(item[0], false))
		check.toggled.connect(func(_on: bool) -> void: _update_preview())
		phys_row.add_child(check)
		physics_checks[item[0]] = check

	# ===== REALTIME: podłoże + nagrody =====
	realtime_section = VBoxContainer.new()
	realtime_section.add_theme_constant_override("separation", 10)
	left.add_child(realtime_section)

	var card_floor := _card("Podłoże", realtime_section)
	var floor_hint := Label.new()
	floor_hint.text = "Wpływa na chód i ślizg bomb. Własne podłoże namalujesz w edytorze mapy."
	floor_hint.add_theme_font_size_override("font_size", 12)
	floor_hint.add_theme_color_override("font_color", COL_MUTED)
	floor_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_floor.add_child(floor_hint)
	var floor_row := HBoxContainer.new()
	floor_row.add_theme_constant_override("separation", 8)
	card_floor.add_child(floor_row)
	var floor_group := ButtonGroup.new()
	var saved_floor := str(AppState.live.get("floor", "grass"))
	for item in FLOORS:
		var fb := Button.new()
		fb.text = item[1]
		fb.toggle_mode = true
		fb.button_group = floor_group
		fb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		fb.custom_minimum_size = Vector2(0, 44)
		fb.button_pressed = item[0] == saved_floor
		fb.tooltip_text = item[3]
		_style_toggle_button(fb, item[2])
		var floor_key: String = item[0]
		fb.pressed.connect(func() -> void:
			_update_preview()
			_request_floor_preview()
			_sync_state_from_ui()
			_update_summary()
		)
		floor_row.add_child(fb)
		floor_buttons[floor_key] = fb
	if not floor_buttons.values().any(func(b: Button) -> bool: return b.button_pressed):
		floor_buttons["grass"].button_pressed = true

	var card_pu := _card("Nagrody ze skrzyń", realtime_section)
	var saved_pu: Dictionary = AppState.live.get("powerups", {})
	powerup_check = CheckBox.new()
	powerup_check.text = "Losuj nagrody ze zniszczonych skrzyń"
	powerup_check.button_pressed = bool(saved_pu.get("enabled", false))
	powerup_check.toggled.connect(func(_on: bool) -> void:
		_apply_powerup_state()
		_sync_state_from_ui()
		_update_summary()
	)
	card_pu.add_child(powerup_check)

	powerup_details = VBoxContainer.new()
	powerup_details.add_theme_constant_override("separation", 8)
	card_pu.add_child(powerup_details)

	var rate_row := HBoxContainer.new()
	rate_row.add_theme_constant_override("separation", 10)
	powerup_details.add_child(rate_row)
	var rate_title := Label.new()
	rate_title.text = "Szansa:"
	rate_title.add_theme_font_size_override("font_size", 13)
	rate_row.add_child(rate_title)
	powerup_rate_slider = HSlider.new()
	powerup_rate_slider.min_value = 10
	powerup_rate_slider.max_value = 100
	powerup_rate_slider.step = 5
	powerup_rate_slider.value = int(round(float(saved_pu.get("rate", 0.3)) * 100.0))
	powerup_rate_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	powerup_rate_slider.scrollable = false
	rate_row.add_child(powerup_rate_slider)
	powerup_rate_label = Label.new()
	powerup_rate_label.custom_minimum_size = Vector2(42, 0)
	powerup_rate_label.text = "%d%%" % int(powerup_rate_slider.value)
	powerup_rate_label.add_theme_color_override("font_color", COL_ACCENT)
	rate_row.add_child(powerup_rate_label)
	powerup_rate_slider.value_changed.connect(func(v: float) -> void:
		powerup_rate_label.text = "%d%%" % int(v)
		_sync_state_from_ui()
		_update_summary()
	)

	var kinds_lbl := Label.new()
	kinds_lbl.text = "Rodzaje nagród:"
	kinds_lbl.add_theme_font_size_override("font_size", 12)
	kinds_lbl.add_theme_color_override("font_color", COL_MUTED)
	powerup_details.add_child(kinds_lbl)
	var kinds_row := HFlowContainer.new()
	kinds_row.add_theme_constant_override("h_separation", 12)
	kinds_row.add_theme_constant_override("v_separation", 4)
	powerup_details.add_child(kinds_row)
	var saved_kinds: Array = saved_pu.get("kinds", [])
	for item in POWERUP_KINDS:
		var kc := CheckBox.new()
		kc.text = item[1]
		kc.button_pressed = saved_kinds.has(item[0])
		kc.toggled.connect(func(_on: bool) -> void:
			_sync_state_from_ui()
			_apply_radius_rule()
		)
		kinds_row.add_child(kc)
		powerup_kind_checks[item[0]] = kc

	# ===== BOMBY (oba tryby) =====
	var card_bombs := _card("Bomby", left)
	var bomb_row := HBoxContainer.new()
	bomb_row.add_theme_constant_override("separation", 14)
	card_bombs.add_child(bomb_row)
	var saved_timer := int(AppState.live.get("bomb_timer", 5))
	var saved_radius := mini(int(AppState.live.get("bomb_radius", 2)), saved_timer - 1)
	bomb_timer_box = _spin("Czas do wybuchu (ticki)", 2, 10, float(saved_timer), bomb_row)
	bomb_timer_box.value_changed.connect(_on_timer_changed)
	bomb_radius_box = _spin("Promień rażenia", 1, maxi(1, saved_timer - 1), float(saved_radius), bomb_row)
	bomb_radius_box.value_changed.connect(_on_radius_changed)
	var bomb_note := Label.new()
	bomb_note.text = "Czas rzeczywisty: przy nagrodzie zasięgu start to 1. Bez niej promień to 1 albo 2. Klasycznie promień < czas wybuchu."
	bomb_note.add_theme_font_size_override("font_size", 12)
	bomb_note.add_theme_color_override("font_color", COL_MUTED)
	bomb_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_bombs.add_child(bomb_note)

	# ===== PLANSZA =====
	var card_board := _card("Plansza", left)
	var size_row := HBoxContainer.new()
	size_row.add_theme_constant_override("separation", 10)
	card_board.add_child(size_row)
	width_box = _spin("Szerokość", 7, 15, float(AppState.live.get("width", 9)), size_row)
	width_box.step = 2
	width_box.value_changed.connect(func(_v: float) -> void: _on_size_changed())
	height_box = _spin("Wysokość", 7, 15, float(AppState.live.get("height", 9)), size_row)
	height_box.step = 2
	height_box.value_changed.connect(func(_v: float) -> void: _on_size_changed())
	var preset_btns := HBoxContainer.new()
	preset_btns.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	preset_btns.size_flags_vertical = Control.SIZE_SHRINK_END
	preset_btns.add_theme_constant_override("separation", 6)
	size_row.add_child(preset_btns)
	for sz in [7, 9, 11, 13, 15]:
		var b := _small_button("%d×%d" % [sz, sz], func() -> void:
			_updating_ui = true
			width_box.value = sz
			height_box.value = sz
			_updating_ui = false
			_on_size_changed()
		, preset_btns)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL

	var dens_header := HBoxContainer.new()
	card_board.add_child(dens_header)
	var dens_title := Label.new()
	dens_title.text = "Zagęszczenie skrzyń"
	dens_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	dens_header.add_child(dens_title)
	density_value_label = Label.new()
	var init_dens := int(round(float(AppState.live.get("box_density", 0.4)) * 100.0))
	density_value_label.text = "%d%%" % init_dens
	density_value_label.add_theme_color_override("font_color", COL_ACCENT)
	dens_header.add_child(density_value_label)
	density_slider = HSlider.new()
	density_slider.min_value = 10
	density_slider.max_value = 70
	density_slider.step = 5
	density_slider.value = init_dens
	density_slider.scrollable = false   # kółko myszy ma przewijać listę ustawień, nie zmieniać suwaka
	density_slider.value_changed.connect(func(v: float) -> void:
		density_value_label.text = "%d%%" % int(v)
		_update_preview()
	)
	card_board.add_child(density_slider)

	var seed_row := HBoxContainer.new()
	seed_row.add_theme_constant_override("separation", 8)
	card_board.add_child(seed_row)
	seed_box = _spin("Układ skrzyń", 1, 9999, float(maxi(1, int(AppState.live.get("seed", 1)))), seed_row)
	seed_box.value_changed.connect(func(_v: float) -> void: _update_preview())
	var rand_btn := Button.new()
	rand_btn.text = "Losuj"
	rand_btn.custom_minimum_size = Vector2(90, 32)
	rand_btn.size_flags_vertical = Control.SIZE_SHRINK_END
	rand_btn.pressed.connect(func() -> void: seed_box.value = (randi() % 9999) + 1)
	seed_row.add_child(rand_btn)

	var map_btn_row := HBoxContainer.new()
	map_btn_row.add_theme_constant_override("separation", 8)
	card_board.add_child(map_btn_row)
	custom_map_button = Button.new()
	custom_map_button.custom_minimum_size = Vector2(0, 36)
	custom_map_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	custom_map_button.pressed.connect(_open_editor)
	map_btn_row.add_child(custom_map_button)
	reset_map_button = Button.new()
	reset_map_button.text = "Wyczyść mapę"
	reset_map_button.custom_minimum_size = Vector2(0, 36)
	reset_map_button.pressed.connect(_reset_custom_map)
	map_btn_row.add_child(reset_map_button)
	_update_custom_map_button()

	# ===== PRAWA KOLUMNA: podgląd + start =====
	var card_preview := _card("Podgląd", right)
	var preview_frame := PanelContainer.new()
	var p_style := StyleBoxFlat.new()
	p_style.bg_color = Color("0a0d12")
	p_style.border_color = COL_CARD_EDGE
	p_style.set_border_width_all(1)
	p_style.set_corner_radius_all(8)
	p_style.set_content_margin_all(8)
	preview_frame.add_theme_stylebox_override("panel", p_style)
	card_preview.add_child(preview_frame)
	preview_panel = Control.new()
	preview_panel.custom_minimum_size = Vector2(300, 300)
	preview_panel.draw.connect(_draw_preview)
	preview_frame.add_child(preview_panel)

	preview_label = Label.new()
	preview_label.add_theme_font_size_override("font_size", 13)
	preview_label.add_theme_color_override("font_color", Color(0.55, 0.9, 0.65))
	preview_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_preview.add_child(preview_label)
	preview_sub_label = Label.new()
	preview_sub_label.add_theme_font_size_override("font_size", 11)
	preview_sub_label.add_theme_color_override("font_color", COL_MUTED)
	preview_sub_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_preview.add_child(preview_sub_label)
	var leg := Label.new()
	leg.text = "Niebieski / czerwony = gracze · brąz = skrzynia · szary = ściana"
	leg.add_theme_font_size_override("font_size", 11)
	leg.add_theme_color_override("font_color", COL_MUTED)
	leg.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_preview.add_child(leg)

	var card_go := _card("Gotowe?", right)
	summary_label = Label.new()
	summary_label.add_theme_font_size_override("font_size", 14)
	summary_label.add_theme_color_override("font_color", COL_TEXT)
	summary_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_go.add_child(summary_label)
	help_label = Label.new()
	help_label.add_theme_font_size_override("font_size", 12)
	help_label.add_theme_color_override("font_color", COL_MUTED)
	help_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	card_go.add_child(help_label)

	start_button = Button.new()
	start_button.text = "Rozpocznij grę"
	start_button.custom_minimum_size = Vector2(0, 52)
	start_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	start_button.add_theme_font_size_override("font_size", 18)
	_style_primary_button(start_button, COL_START)
	start_button.pressed.connect(_on_start)
	card_go.add_child(start_button)

	var defaults_btn := Button.new()
	defaults_btn.text = "Przywróć domyślne ustawienia"
	defaults_btn.custom_minimum_size = Vector2(0, 36)
	defaults_btn.pressed.connect(_on_restore_defaults)
	card_go.add_child(defaults_btn)

	# ===== DEVELOPER =====
	var card_replays := _card("Powtórki", dev_column)
	_button("Przykładowa powtórka", _on_mock_replay, card_replays)
	_button("Otwórz plik JSON…", _on_open_file, card_replays)
	var list_lbl := Label.new()
	list_lbl.text = "Zapisane na serwerze:"
	list_lbl.add_theme_font_size_override("font_size", 12)
	list_lbl.add_theme_color_override("font_color", COL_MUTED)
	card_replays.add_child(list_lbl)
	replay_list = ItemList.new()
	replay_list.custom_minimum_size = Vector2(0, 200)
	replay_list.item_clicked.connect(func(index: int, _pos: Vector2, _btn: int) -> void: _on_server_replay(index))
	card_replays.add_child(replay_list)
	_small_button("Odśwież listę", _request_replays, card_replays)

	var card_tools := _card("Narzędzia", dev_column)
	var res_btn := _button("Wyniki i turniej botów", _open_results, card_tools)
	_style_primary_button(res_btn, Color("2a5a8a"))
	_button("Zakończ program", func() -> void: get_tree().quit(), card_tools)

	status_label = Label.new()
	status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	status_label.add_theme_color_override("font_color", Color(1.0, 0.65, 0.5))
	outer.add_child(status_label)

	file_dialog = FileDialog.new()
	file_dialog.title = "Wybierz plik powtórki"
	file_dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
	file_dialog.access = FileDialog.ACCESS_FILESYSTEM
	file_dialog.filters = PackedStringArray(["*.json ; Powtórki (JSON)"])
	file_dialog.file_selected.connect(_open_replay)
	add_child(file_dialog)

	_updating_ui = false
	_fill_bots()
	_on_dev_toggled(dev_toggle.button_pressed)
	_apply_engine_state()


func _on_restore_defaults() -> void:
	_updating_ui = true
	AppState.reset_live_to_defaults()
	_custom_walls = []
	_custom_floor = []
	_fill_bots()
	tps_box.value = float(AppState.live.get("tps", 6.0))
	width_box.value = float(AppState.live.get("width", 9))
	height_box.value = float(AppState.live.get("height", 9))
	seed_box.value = float(AppState.live.get("seed", 1))
	var d_pct := int(round(float(AppState.live.get("box_density", 0.4)) * 100.0))
	density_slider.value = d_pct
	density_value_label.text = "%d%%" % d_pct
	bomb_timer_box.value = float(AppState.live.get("bomb_timer", 5))
	bomb_radius_box.max_value = bomb_timer_box.value - 1
	bomb_radius_box.value = float(AppState.live.get("bomb_radius", 2))
	var phys: Dictionary = AppState.live.get("physics", {})
	for k in physics_checks:
		physics_checks[k].button_pressed = bool(phys.get(k, false))
	var eng := str(AppState.live.get("engine", "realtime"))
	if engine_buttons.has(eng):
		engine_buttons[eng].button_pressed = true
	var fl := str(AppState.live.get("floor", "grass"))
	if floor_buttons.has(fl):
		floor_buttons[fl].button_pressed = true
	var pu: Dictionary = AppState.live.get("powerups", {})
	powerup_check.button_pressed = bool(pu.get("enabled", false))
	powerup_rate_slider.value = int(round(float(pu.get("rate", 0.3)) * 100.0))
	powerup_rate_label.text = "%d%%" % int(powerup_rate_slider.value)
	for key in powerup_kind_checks:
		powerup_kind_checks[key].button_pressed = (pu.get("kinds", []) as Array).has(key)
	_updating_ui = false
	_apply_engine_state()
	_update_custom_map_button()
	_update_preview()
	status_label.text = "Przywrócono domyślne ustawienia."

func _on_dev_toggled(enabled: bool) -> void:
	AppState.dev_mode = enabled
	dev_column.visible = enabled
	if enabled and not _replays_loaded:
		_request_replays()
	if not _updating_ui:
		AppState.save_settings()


func _on_size_changed() -> void:
	if _updating_ui:
		return
	_updating_ui = true
	var w := int(width_box.value)
	var h := int(height_box.value)
	if w % 2 == 0:
		w += 1
		width_box.value = w
	if h % 2 == 0:
		h += 1
		height_box.value = h
	_updating_ui = false
	if not _has_active_custom_walls(w, h):
		_custom_walls = []
	if not _has_active_custom_floor(w, h):
		_custom_floor = []
	_floor_req_key = ""
	_update_custom_map_button()
	_update_preview()
	_request_floor_preview()


func _fire_up_active() -> bool:
	if _engine_key() != "realtime" or powerup_check == null or not powerup_check.button_pressed:
		return false
	var box: CheckBox = powerup_kind_checks.get("fire_up")
	return box != null and box.button_pressed


func _apply_radius_rule() -> void:
	if bomb_radius_box == null or _updating_ui:
		return
	if _engine_key() != "realtime":
		bomb_radius_box.editable = true
		return
	_updating_ui = true
	if _fire_up_active():
		bomb_radius_box.min_value = 1
		bomb_radius_box.max_value = 1
		bomb_radius_box.value = 1
		bomb_radius_box.editable = false
	else:
		var current := clampi(int(round(bomb_radius_box.value)), 1, 2)
		bomb_radius_box.editable = true
		bomb_radius_box.min_value = 1
		bomb_radius_box.max_value = 2
		bomb_radius_box.value = current
	_updating_ui = false


func _on_timer_changed(value: float) -> void:
	if _engine_key() != "realtime":
		if bomb_radius_box.value >= value:
			bomb_radius_box.value = value - 1
		bomb_radius_box.max_value = maxi(1, int(value) - 1)
	_apply_radius_rule()
	_sync_state_from_ui()


func _on_radius_changed(value: float) -> void:
	if _updating_ui:
		return
	if _engine_key() != "realtime" and value >= bomb_timer_box.value:
		bomb_radius_box.value = bomb_timer_box.value - 1
	_apply_radius_rule()
	_sync_state_from_ui()


# --- pomocnicze komponenty stylu UI ---

func _style_primary_button(btn: Button, bg_col: Color) -> void:
	btn.add_theme_color_override("font_color", Color(0.96, 1.0, 0.96))
	var normal := StyleBoxFlat.new()
	normal.bg_color = bg_col
	normal.set_corner_radius_all(8)
	normal.content_margin_left = 14
	normal.content_margin_right = 14
	normal.content_margin_top = 8
	normal.content_margin_bottom = 8
	var hover := normal.duplicate() as StyleBoxFlat
	hover.bg_color = bg_col.lightened(0.12)
	var pressed := normal.duplicate() as StyleBoxFlat
	pressed.bg_color = bg_col.darkened(0.12)
	btn.add_theme_stylebox_override("normal", normal)
	btn.add_theme_stylebox_override("hover", hover)
	btn.add_theme_stylebox_override("pressed", pressed)


## Przełącznik trybu/podłoża: wciśnięty ma kolor akcentu, zwykły jest ciemny.
func _style_toggle_button(btn: Button, accent: Color) -> void:
	var off := StyleBoxFlat.new()
	off.bg_color = Color("1c2330")
	off.border_color = COL_CARD_EDGE
	off.set_border_width_all(1)
	off.set_corner_radius_all(8)
	off.content_margin_left = 10
	off.content_margin_right = 10
	off.content_margin_top = 8
	off.content_margin_bottom = 8
	var on := off.duplicate() as StyleBoxFlat
	on.bg_color = accent.darkened(0.35)
	on.border_color = accent
	on.set_border_width_all(2)
	var hover := off.duplicate() as StyleBoxFlat
	hover.bg_color = Color("242c3a")
	hover.border_color = accent.darkened(0.15)
	btn.add_theme_stylebox_override("normal", off)
	btn.add_theme_stylebox_override("hover", hover)
	btn.add_theme_stylebox_override("pressed", on)
	btn.add_theme_color_override("font_color", COL_TEXT)
	btn.add_theme_color_override("font_pressed_color", Color.WHITE)
	btn.add_theme_color_override("font_hover_color", Color.WHITE)


func _card(title_text: String, parent: Control) -> VBoxContainer:
	var panel := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = COL_CARD
	style.border_color = COL_CARD_EDGE
	style.set_border_width_all(1)
	style.set_corner_radius_all(10)
	style.content_margin_left = 14
	style.content_margin_top = 12
	style.content_margin_right = 14
	style.content_margin_bottom = 14
	panel.add_theme_stylebox_override("panel", style)
	parent.add_child(panel)

	var vbox := VBoxContainer.new()
	vbox.add_theme_constant_override("separation", 8)
	panel.add_child(vbox)

	var lbl := Label.new()
	lbl.text = title_text
	lbl.add_theme_font_size_override("font_size", 13)
	lbl.add_theme_color_override("font_color", COL_ACCENT)
	vbox.add_child(lbl)
	return vbox


func _labeled_option(text: String, parent: Control) -> OptionButton:
	var vbox := VBoxContainer.new()
	parent.add_child(vbox)
	vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var label := Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", 12)
	label.add_theme_color_override("font_color", COL_MUTED)
	vbox.add_child(label)
	var option := OptionButton.new()
	option.custom_minimum_size = Vector2(0, 34)
	vbox.add_child(option)
	return option


func _spin(text: String, low: float, high: float, value: float, parent: Control) -> SpinBox:
	var vbox := VBoxContainer.new()
	parent.add_child(vbox)
	var label := Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", 12)
	label.add_theme_color_override("font_color", COL_MUTED)
	vbox.add_child(label)
	var box := SpinBox.new()
	box.min_value = low
	box.max_value = high
	box.value = value
	box.custom_minimum_size = Vector2(110, 32)
	vbox.add_child(box)
	return box


func _button(text: String, callback: Callable, parent: Control) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(0, 34)
	b.pressed.connect(callback)
	parent.add_child(b)
	return b


func _small_button(text: String, callback: Callable, parent: Control) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(0, 28)
	b.add_theme_font_size_override("font_size", 12)
	b.pressed.connect(callback)
	parent.add_child(b)
	return b
