extends Node2D
## Rysuje stan gry z wiadomości `state` (docs/protokol.md). Plansza (podłoże, ściany, skrzynie) jest
## rysowana osobno w `BoardStatic` i przerysowywana tylko przy zmianie. Tu rysujemy ruchome elementy.
## Między kolejnymi stanami pozycje ciał są interpolowane: `alpha` animuje Tween (powtórki, tryb
## klasyczny) albo ustawia go bezpośrednio `game.gd` (tryb czasu rzeczywistego).

const BoardStatic := preload("res://scripts/board_static.gd")
## Kolory kafli nagród (ikony rysowane wektorowo w `_draw_item_icon`).
const ITEM_STYLE := {
	"bomb_up": Color("c0392b"),
	"fire_up": Color("e67e22"),
	"speed_up": Color("17a2b8"),
	"kick": Color("8e44ad"),
	"throw": Color("27ae60"),
}
const FLAME := Color(1.0, 0.5, 0.1, 0.92)
const FLAME_CORE := Color(1.0, 0.92, 0.35, 0.95)
const BOMB_BODY := Color("1a1a20")
const BOMB_RIM := Color("2c2c36")
const BOMB_SHINE := Color(1, 1, 1, 0.38)
const BOMB_CAP := Color("6b7280")
const BOMB_FUSE := Color("c4a574")
const BOMB_SPARK := Color("ffb347")
const BOMB_SPARK_CORE := Color("fff1a8")
const OBSTACLE := Color("8e44ad")
const OBSTACLE_EDGE := Color("5b2c6f")
const PLAYER_COLORS := [Color("4ea8ff"), Color("ff5d73"), Color("3dcc8a"), Color("e8a838")]
const PLAYER_LABELS := "ABCD"

var state: Dictionary = {}
var prev: Dictionary = {}
var cell := 64.0
## Przelicznik prędkości ze stanu na "pola/tick" dla smugi (w trybie realtime prędkość jest w polach/s).
var velocity_scale := 1.0
var player_trail := true
var show_danger := true
var show_plans := true
var alpha := 1.0:
	set(value):
		alpha = value
		queue_redraw()

var _font: Font
var _tween: Tween
var _static: Node2D


func _ready() -> void:
	_font = ThemeDB.fallback_font
	_static = BoardStatic.new()
	add_child(_static)


## Przerysowuje warstwę statyczną (po zmianie planszy albo rozmiaru pola).
func refresh_static() -> void:
	if _static != null:
		_static.queue_redraw()


func _static_changed(old_state: Dictionary, new_state: Dictionary) -> bool:
	if old_state.is_empty():
		return true
	return old_state.get("grid") != new_state.get("grid") or old_state.get("floor") != new_state.get("floor")


## Tryb czasu rzeczywistego: nowy snapshot staje się stanem docelowym, a poprzedni punktem wyjścia;
## `alpha` (0..1) ustawia potem `game.gd` w każdej klatce.
func push_realtime(new_state: Dictionary) -> void:
	if _tween != null and _tween.is_valid():
		_tween.kill()
	if _static_changed(state, new_state):
		refresh_static()
	prev = state
	state = new_state
	alpha = 0.0 if not prev.is_empty() else 1.0
	_spawn_effects(new_state.get("events", []))


## Pokazuje nowy stan. Gdy `duration` > 0, ciała przesuwają się płynnie od poprzedniego stanu,
## a zdarzenia (wybuchy, kopnięcia, odrzut, zderzenia) dostają efekty cząsteczkowe.
func set_state(new_state: Dictionary, duration: float) -> void:
	if _static_changed(state, new_state):
		refresh_static()
	prev = state if duration > 0.0 else {}
	state = new_state
	if _tween != null and _tween.is_valid():
		_tween.kill()
	if duration > 0.0 and not prev.is_empty():
		alpha = 0.0
		_tween = create_tween()
		_tween.tween_property(self, "alpha", 1.0, duration)
		_spawn_effects(new_state.get("events", []))
	else:
		alpha = 1.0
	queue_redraw()


# --- efekty ---

func _spawn_effects(events: Array) -> void:
	for e in events:
		var pos := cell_center(Vector2(float(e.get("x", 0)), float(e.get("y", 0))))
		match e.get("type", ""):
			"explosion":
				_burst(pos, FLAME, 48, cell * 4.0, Vector2.ZERO, 180.0, 0.6)
				for d in e.get("open", []):
					var dir := Vector2(float(d[0]), float(d[1]))
					_burst(pos + dir * cell * float(e.get("radius", 2)), FLAME_CORE, 10, cell * 2.0, dir, 35.0, 0.45)
			"kick", "push":
				_burst(pos, Color(0.9, 0.9, 0.85, 0.9), 14, cell * 2.0, Vector2.ZERO, 180.0, 0.35)
			"knock":
				var v := Vector2(float(e.get("vx", 0.0)), float(e.get("vy", 0.0)))
				_burst(pos, Color(1.0, 0.95, 0.4), 18, cell * 3.0, -v.normalized(), 40.0, 0.4)
			"collision":
				_burst(pos, Color(1, 1, 1, 0.9), 10, cell * 2.5, Vector2.ZERO, 180.0, 0.25)
			"pickup":
				var col: Color = ITEM_STYLE.get(str(e.get("kind", "")), Color.WHITE)
				_burst(pos, col, 22, cell * 3.0, Vector2.ZERO, 180.0, 0.5)
			"item_spawn":
				_burst(pos, Color(1, 1, 1, 0.8), 8, cell * 1.5, Vector2.ZERO, 180.0, 0.3)
			"item_burn":
				_burst(pos, Color(0.3, 0.3, 0.3, 0.8), 10, cell * 2.0, Vector2.ZERO, 180.0, 0.4)
			"throw":
				_burst(pos, Color(0.9, 0.95, 1.0, 0.8), 10, cell * 1.8, Vector2.ZERO, 180.0, 0.3)
			"land":
				_burst(pos, Color(0.85, 0.8, 0.6, 0.8), 12, cell * 2.0, Vector2.ZERO, 180.0, 0.3)
			"death":
				_burst(pos, Color(1, 1, 1, 0.9), 26, cell * 3.5, Vector2.ZERO, 180.0, 0.6)


func _burst(pos: Vector2, color: Color, amount: int, speed: float, direction: Vector2, spread: float,
		lifetime: float) -> void:
	var p := CPUParticles2D.new()
	p.position = pos
	p.one_shot = true
	p.amount = amount
	p.lifetime = lifetime
	p.explosiveness = 0.9
	p.direction = direction if direction != Vector2.ZERO else Vector2.RIGHT
	p.spread = spread
	p.gravity = Vector2.ZERO
	p.initial_velocity_min = speed * 0.35
	p.initial_velocity_max = speed
	p.damping_min = speed * 1.2
	p.damping_max = speed * 1.8
	p.scale_amount_min = cell * 0.08
	p.scale_amount_max = cell * 0.2
	var ramp := Gradient.new()
	ramp.set_color(0, color)
	ramp.set_color(1, Color(color, 0.0))
	p.color_ramp = ramp
	p.finished.connect(p.queue_free)
	add_child(p)
	p.emitting = true


func board_size() -> Vector2i:
	if state.is_empty():
		return Vector2i(9, 9)
	return Vector2i(int(state["width"]), int(state["height"]))


func set_overlay(overlay: String, enabled: bool) -> void:
	if overlay == "danger":
		show_danger = enabled
	elif overlay == "plans":
		show_plans = enabled
	queue_redraw()


func cell_center(pos: Vector2) -> Vector2:
	return (pos + Vector2(0.5, 0.5)) * cell


func _draw() -> void:
	if state.is_empty():
		return
	_draw_flames()
	if show_danger:
		_draw_danger()
	_draw_obstacles()
	_draw_items()
	_draw_bombs()
	if show_plans:
		_draw_plans()
	_draw_players()
	_draw_bomb_badges()


## Nagrody leżące na planszy: kolorowa płytka z ikoną (nie literą) i lekkim „oddychaniem”.
func _draw_items() -> void:
	var items: Array = state.get("items", [])
	if items.is_empty():
		return
	var pulse := 1.0 + 0.06 * sin(Time.get_ticks_msec() / 160.0)
	var half := cell * 0.34 * pulse
	for it in items:
		var kind := str(it["kind"])
		var col: Color = ITEM_STYLE.get(kind, Color.GRAY)
		var c := cell_center(Vector2(float(it["x"]), float(it["y"])))
		var r := Rect2(c - Vector2(half, half), Vector2(half, half) * 2.0)
		draw_rect(r, Color(0, 0, 0, 0.35))
		draw_rect(r.grow(-cell * 0.04), col)
		draw_rect(r.grow(-cell * 0.04), Color(1, 1, 1, 0.9), false, maxf(2.0, cell * 0.04))
		_draw_item_icon(kind, c, half * 0.72)


## Ikony nagród (wektorowo w tym pliku): bomb_up, fire_up, speed_up, kick, throw.
func _draw_item_icon(kind: String, c: Vector2, size: float) -> void:
	var ink := Color(1, 1, 1, 0.96)
	var soft := Color(1, 1, 1, 0.55)
	match kind:
		"bomb_up":
			_draw_bomb_glyph(c + Vector2(-size * 0.08, size * 0.1), size * 0.62, ink, soft)
			_draw_plus_badge(c + Vector2(size * 0.38, -size * 0.38), size * 0.38)
		"fire_up":
			_draw_blast_glyph(c, size, ink)
		"speed_up":
			_draw_bolt_glyph(c, size, ink)
		"kick":
			_draw_boot_glyph(c, size, ink, soft)
		"throw":
			_draw_bomb_glyph(c + Vector2(0, size * 0.18), size * 0.58, ink, soft)
			_draw_throw_arc(c, size, ink)
		_:
			draw_circle(c, size * 0.35, ink)


## Plus na ciemnej plakietce (czytelny na jasnym glifie bomby).
func _draw_plus_badge(c: Vector2, size: float) -> void:
	draw_circle(c, size * 0.95, Color(0.12, 0.12, 0.14, 0.92))
	draw_circle(c, size * 0.95, Color(1, 0.92, 0.35), false, maxf(1.5, size * 0.12))
	var w := maxf(2.0, size * 0.32)
	var arm := size * 0.55
	var gold := Color(1.0, 0.92, 0.35)
	draw_line(c + Vector2(-arm, 0), c + Vector2(arm, 0), gold, w, true)
	draw_line(c + Vector2(0, -arm), c + Vector2(0, arm), gold, w, true)


func _draw_bomb_glyph(c: Vector2, radius: float, body: Color, shine: Color) -> void:
	draw_circle(c, radius, body)
	draw_circle(c + Vector2(-radius, -radius) * 0.32, radius * 0.22, shine)
	var cap_h := radius * 0.28
	var cap_w := radius * 0.55
	draw_rect(Rect2(c.x - cap_w * 0.5, c.y - radius - cap_h * 0.35, cap_w, cap_h), body.lightened(0.25))
	var fuse_a := c + Vector2(0, -radius - cap_h * 0.2)
	var fuse_b := fuse_a + Vector2(radius * 0.45, -radius * 0.55)
	draw_line(fuse_a, fuse_b, BOMB_FUSE, maxf(1.5, radius * 0.14), true)
	draw_circle(fuse_b, maxf(1.8, radius * 0.18), BOMB_SPARK)
	draw_circle(fuse_b, maxf(1.0, radius * 0.08), BOMB_SPARK_CORE)


## Większy zasięg: krzyż wybuchu (4 ramiona) z plusem w środku.
func _draw_blast_glyph(c: Vector2, size: float, color: Color) -> void:
	var arm_w := maxf(2.5, size * 0.28)
	var arm_len := size * 0.92
	var tip := size * 0.22
	for dir: Vector2 in [Vector2(0, -1), Vector2(0, 1), Vector2(-1, 0), Vector2(1, 0)]:
		var tip_pt: Vector2 = c + dir * arm_len
		var base: Vector2 = c + dir * (size * 0.18)
		var side: Vector2 = Vector2(-dir.y, dir.x) * tip
		draw_colored_polygon(PackedVector2Array([
			base + side, tip_pt, base - side, c
		]), color)
	draw_circle(c, size * 0.28, color)
	var plus_w := maxf(2.0, size * 0.16)
	var plus_arm := size * 0.16
	var dark := Color(0.15, 0.08, 0.02, 0.95)
	draw_line(c + Vector2(-plus_arm, 0), c + Vector2(plus_arm, 0), dark, plus_w, true)
	draw_line(c + Vector2(0, -plus_arm), c + Vector2(0, plus_arm), dark, plus_w, true)


func _draw_bolt_glyph(c: Vector2, size: float, color: Color) -> void:
	var pts := PackedVector2Array([
		c + Vector2(size * 0.1, -size),
		c + Vector2(size * 0.55, -size),
		c + Vector2(size * 0.05, -size * 0.08),
		c + Vector2(size * 0.45, -size * 0.08),
		c + Vector2(-size * 0.35, size),
		c + Vector2(-size * 0.05, size * 0.05),
		c + Vector2(-size * 0.55, size * 0.05),
	])
	draw_colored_polygon(pts, color)


func _draw_boot_glyph(c: Vector2, size: float, color: Color, soft: Color) -> void:
	# Cholewka + podeszwa skierowana w prawo (kopnięcie).
	var upper := PackedVector2Array([
		c + Vector2(-size * 0.55, -size * 0.55),
		c + Vector2(size * 0.05, -size * 0.55),
		c + Vector2(size * 0.15, size * 0.15),
		c + Vector2(-size * 0.45, size * 0.25),
	])
	draw_colored_polygon(upper, color)
	var sole := PackedVector2Array([
		c + Vector2(-size * 0.5, size * 0.05),
		c + Vector2(size * 0.75, size * 0.05),
		c + Vector2(size * 0.85, size * 0.35),
		c + Vector2(size * 0.55, size * 0.55),
		c + Vector2(-size * 0.55, size * 0.45),
	])
	draw_colored_polygon(sole, soft)
	# Krótka smuga ruchu za butem.
	var w := maxf(1.5, size * 0.1)
	draw_line(c + Vector2(-size * 0.95, -size * 0.15), c + Vector2(-size * 0.55, -size * 0.15), soft, w, true)
	draw_line(c + Vector2(-size * 0.9, size * 0.1), c + Vector2(-size * 0.5, size * 0.1), soft, w, true)


func _draw_throw_arc(c: Vector2, size: float, color: Color) -> void:
	var w := maxf(2.0, size * 0.14)
	var a := c + Vector2(-size * 0.85, size * 0.15)
	var b := c + Vector2(0, -size * 0.85)
	var d := c + Vector2(size * 0.85, -size * 0.15)
	draw_polyline(PackedVector2Array([a, b, d]), color, w, true)
	# Groty kierunku lotu.
	draw_line(d, d + Vector2(-size * 0.28, -size * 0.08), color, w, true)
	draw_line(d, d + Vector2(-size * 0.08, size * 0.28), color, w, true)


func _draw_flames() -> void:
	for f in state["flames"]:
		var r := Rect2(float(f[0]) * cell, float(f[1]) * cell, cell, cell)
		draw_rect(r.grow(-cell * 0.03), FLAME)
		draw_rect(r.grow(-cell * 0.22), FLAME_CORE)


## Nakładka zagrożeń: pole rażenia rysujemy dopiero od ≤4 ticków do wybuchu (nie od razu po postawieniu).
const DANGER_WARN_TICKS := 4

func _draw_danger() -> void:
	var debug: Dictionary = state.get("debug", {})
	var danger: Dictionary = debug.get("danger", {})
	var font_size := int(cell * 0.26)
	for key in danger:
		var t := int(danger[key])
		if t > DANGER_WARN_TICKS:
			continue
		var parts := String(key).split(",")
		var r := Rect2(int(parts[0]) * cell, int(parts[1]) * cell, cell, cell)
		var urgency := clampf(1.0 - (t - 1) / float(DANGER_WARN_TICKS), 0.25, 1.0)
		draw_rect(r, Color(0.95, 0.1, 0.1, 0.18 + 0.4 * urgency))
		draw_string(_font, r.position + Vector2(cell * 0.07, cell * 0.3), str(t),
				HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, Color(1, 1, 1, 0.95))


func _draw_obstacles() -> void:
	var old := _by_id(prev.get("obstacles", []))
	var half := cell * 0.42
	for o in state["obstacles"]:
		var c := cell_center(_interpolated(o, old))
		var r := Rect2(c - Vector2(half, half), Vector2(half, half) * 2.0)
		draw_rect(r, OBSTACLE)
		draw_rect(r, OBSTACLE_EDGE, false, maxf(2.0, cell * 0.06))


func _draw_bombs() -> void:
	var old := _by_id(prev.get("bombs", []))
	var font_size := int(cell * 0.26)
	var radius := cell * 0.30
	for b in state["bombs"]:
		var c := cell_center(_interpolated(b, old))
		_draw_trail(c, b, Color(0.95, 0.95, 0.95))
		var timer := int(b["timer"])
		var ring: Color = PLAYER_COLORS[int(b["owner"]) % PLAYER_COLORS.size()]
		var urgent := timer <= DANGER_WARN_TICKS
		if urgent:
			ring = Color(1.0, 0.25, 0.1)
		var fly := float(b.get("fly", 0.0))
		if fly > 0.0:
			draw_circle(c, radius * 0.7, Color(0, 0, 0, 0.25))
			c.y -= sin(PI * fly) * cell * 0.9
		_draw_bomb_sprite(c, radius, ring, urgent)
		draw_string(_font, c + Vector2(-cell * 0.5, font_size * 0.42), str(timer),
				HORIZONTAL_ALIGNMENT_CENTER, cell, font_size, Color.WHITE)


## Klasyczna bomba: kulisty korpus, metalowa nakładka, lont z iskrą i obręcz właściciela.
func _draw_bomb_sprite(c: Vector2, radius: float, ring: Color, urgent: bool) -> void:
	draw_circle(c + Vector2(radius * 0.08, radius * 0.12), radius * 1.02, Color(0, 0, 0, 0.28))
	draw_circle(c, radius, BOMB_BODY)
	draw_arc(c, radius * 0.92, 0.15, PI + 0.4, 24, BOMB_RIM, maxf(1.5, radius * 0.12), true)
	draw_circle(c + Vector2(-radius, -radius) * 0.32, radius * 0.22, BOMB_SHINE)
	var cap_w := radius * 0.62
	var cap_h := radius * 0.34
	draw_rect(Rect2(c.x - cap_w * 0.5, c.y - radius - cap_h * 0.15, cap_w, cap_h), BOMB_CAP)
	draw_rect(Rect2(c.x - cap_w * 0.35, c.y - radius - cap_h * 0.05, cap_w * 0.7, cap_h * 0.45),
			BOMB_CAP.lightened(0.25))
	var fuse_a := Vector2(c.x, c.y - radius - cap_h * 0.05)
	var fuse_b := fuse_a + Vector2(radius * 0.55, -radius * 0.7)
	var fuse_mid := fuse_a.lerp(fuse_b, 0.45) + Vector2(radius * 0.12, -radius * 0.05)
	draw_polyline(PackedVector2Array([fuse_a, fuse_mid, fuse_b]), BOMB_FUSE, maxf(1.6, radius * 0.16), true)
	var spark_r := radius * (0.22 if urgent else 0.16)
	if urgent:
		spark_r *= 1.0 + 0.18 * sin(Time.get_ticks_msec() / 70.0)
	draw_circle(fuse_b, spark_r * 1.35, Color(BOMB_SPARK, 0.35))
	draw_circle(fuse_b, spark_r, BOMB_SPARK)
	draw_circle(fuse_b, spark_r * 0.4, BOMB_SPARK_CORE)
	draw_arc(c, radius, 0.0, TAU, 32, ring, maxf(2.0, cell * 0.05), true)


func _draw_plans() -> void:
	var debug: Dictionary = state.get("debug", {})
	var plans: Dictionary = debug.get("plans", {})
	for key in plans:
		var plan: Array = plans[key]
		if plan.size() < 2:
			continue
		var points := PackedVector2Array()
		for p in plan:
			points.append(cell_center(Vector2(float(p[0]), float(p[1]))))
		var color: Color = PLAYER_COLORS[int(key) % PLAYER_COLORS.size()]
		color.a = 0.85
		draw_polyline(points, color, maxf(3.0, cell * 0.07), true)
		draw_circle(points[points.size() - 1], cell * 0.11, color)


func _draw_players() -> void:
	var old: Array = prev.get("players", [])
	var font_size := int(cell * 0.34)
	var radius := cell * 0.36
	for p in state["players"]:
		var pid := int(p["id"])
		var pos := Vector2(float(p["x"]), float(p["y"]))
		if alpha < 1.0 and pid < old.size():
			var o: Dictionary = old[pid]
			pos = Vector2(float(o["x"]), float(o["y"])).lerp(pos, alpha)
		var c := cell_center(pos)
		var alive: bool = p["alive"]
		var color: Color = PLAYER_COLORS[pid % PLAYER_COLORS.size()]
		if alive and player_trail:
			_draw_trail(c, p, color)
		if not alive:
			color = color.darkened(0.55)
			color.a = 0.7
		draw_circle(c, radius, color)
		draw_arc(c, radius, 0.0, TAU, 32, Color(1, 1, 1, 0.9 if alive else 0.4), maxf(2.0, cell * 0.04), true)
		var label := PLAYER_LABELS[pid] if pid < PLAYER_LABELS.length() else str(pid + 1)
		draw_string(_font, c + Vector2(-cell * 0.5, font_size * 0.36), label,
				HORIZONTAL_ALIGNMENT_CENTER, cell, font_size, Color.WHITE)
		if p.get("stunned", false):
			draw_arc(c, radius * 1.25, 0.0, TAU, 24, Color(1.0, 0.9, 0.2), maxf(2.0, cell * 0.05), true)
		if not alive:
			var d := radius * 0.75
			var width := maxf(3.0, cell * 0.08)
			draw_line(c + Vector2(-d, -d), c + Vector2(d, d), Color(0.08, 0.08, 0.08), width)
			draw_line(c + Vector2(d, -d), c + Vector2(-d, d), Color(0.08, 0.08, 0.08), width)


## Bomba pod graczem jest zasłonięta, więc pokazujemy ją dodatkowo jako znaczek w rogu pola.
func _draw_bomb_badges() -> void:
	var font_size := int(cell * 0.18)
	var radius := cell * 0.15
	for b in state["bombs"]:
		var pos := Vector2(float(b["x"]), float(b["y"]))
		for p in state["players"]:
			if not p["alive"] or Vector2(float(p["x"]), float(p["y"])).distance_to(pos) >= 0.5:
				continue
			var c := cell_center(pos) + Vector2(cell, cell) * 0.3
			var ring: Color = PLAYER_COLORS[int(b["owner"]) % PLAYER_COLORS.size()]
			draw_circle(c, radius, BOMB_BODY)
			draw_circle(c + Vector2(-radius * 0.3, -radius * 0.3), radius * 0.2, BOMB_SHINE)
			draw_rect(Rect2(c.x - radius * 0.28, c.y - radius * 1.05, radius * 0.56, radius * 0.28), BOMB_CAP)
			draw_line(c + Vector2(0, -radius * 0.95), c + Vector2(radius * 0.35, -radius * 1.45),
					BOMB_FUSE, maxf(1.2, radius * 0.18), true)
			draw_circle(c + Vector2(radius * 0.35, -radius * 1.45), maxf(1.2, radius * 0.18), BOMB_SPARK)
			draw_arc(c, radius, 0.0, TAU, 24, ring, maxf(1.5, cell * 0.03), true)
			draw_string(_font, c + Vector2(-radius, font_size * 0.36), str(int(b["timer"])),
					HORIZONTAL_ALIGNMENT_CENTER, radius * 2.0, font_size, Color.WHITE)
			break


## Smuga za ciałem w ślizgu: długość rośnie z prędkością (pola/tick).
func _draw_trail(c: Vector2, body: Dictionary, color: Color) -> void:
	var v := Vector2(float(body.get("vx", 0.0)), float(body.get("vy", 0.0))) * velocity_scale
	if v.length() < 0.01:
		return
	var tail := c - v.normalized() * cell * minf(1.6, 0.35 + v.length() * 0.6)
	var width := cell * 0.28
	for i in 4:
		var t := float(i) / 4.0
		var col := Color(color, 0.35 * (1.0 - t))
		draw_line(c.lerp(tail, t), c.lerp(tail, t + 0.25), col, width * (1.0 - t * 0.7), true)


func _interpolated(item: Dictionary, old_items: Dictionary) -> Vector2:
	var pos := Vector2(float(item["x"]), float(item["y"]))
	var key := int(item["id"])
	if alpha < 1.0 and old_items.has(key):
		var o: Dictionary = old_items[key]
		return Vector2(float(o["x"]), float(o["y"])).lerp(pos, alpha)
	return pos


func _by_id(items: Array) -> Dictionary:
	var result := {}
	for item in items:
		result[int(item["id"])] = item
	return result
