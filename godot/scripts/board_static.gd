extends Node2D
## Statyczna warstwa planszy: podłoże, ściany i skrzynie. Rysowana pod `BoardView` (show_behind_parent)
## i przerysowywana tylko przy zmianie planszy albo rozmiaru pola, a nie co klatkę animacji.

const FLOOR_A := Color("4c8c4a")
const FLOOR_B := Color("468446")
const ICE_A := Color("a8d8ee")
const ICE_B := Color("9bcde6")
const ICE_SHINE := Color(1, 1, 1, 0.55)
const SAND_A := Color("d9c48a")
const SAND_B := Color("d0ba7c")
const SAND_DOT := Color("b39d62")
const WALL := Color("4f535e")
const WALL_TOP := Color("6b7080")
const BOX := Color("b07a3b")
const BOX_EDGE := Color("70491f")

var view: Node2D


func _ready() -> void:
	show_behind_parent = true
	view = get_parent() as Node2D


func _draw() -> void:
	if view == null or view.state.is_empty():
		return
	var cell: float = view.cell
	var grid: Array = view.state["grid"]
	var floor_rows: Array = view.state.get("floor", [])
	var edge := maxf(2.0, cell * 0.05)
	for y in grid.size():
		var row: String = grid[y]
		var frow: String = floor_rows[y] if y < floor_rows.size() else ""
		for x in row.length():
			var r := Rect2(x * cell, y * cell, cell, cell)
			var ch := row[x]
			if ch == "#":
				draw_rect(r, WALL)
				draw_rect(r.grow(-cell * 0.1), WALL_TOP)
				continue
			_draw_floor(r, x, y, frow[x] if x < frow.length() else "g", cell)
			if ch == "+":
				var b := r.grow(-cell * 0.07)
				draw_rect(b, BOX)
				draw_rect(b, BOX_EDGE, false, edge)
				draw_line(b.position, b.end, BOX_EDGE, edge * 0.8)
				draw_line(Vector2(b.end.x, b.position.y), Vector2(b.position.x, b.end.y), BOX_EDGE, edge * 0.8)


func _draw_floor(r: Rect2, x: int, y: int, kind: String, cell: float) -> void:
	var odd := (x + y) % 2 == 0
	match kind:
		"i":
			draw_rect(r, ICE_A if odd else ICE_B)
			var w := maxf(1.5, cell * 0.04)
			draw_line(r.position + Vector2(cell * 0.2, cell * 0.45), r.position + Vector2(cell * 0.45, cell * 0.2), ICE_SHINE, w)
			draw_line(r.position + Vector2(cell * 0.45, cell * 0.8), r.position + Vector2(cell * 0.8, cell * 0.45), ICE_SHINE, w)
		"s":
			draw_rect(r, SAND_A if odd else SAND_B)
			var seed_val := (x * 73 + y * 151) % 7
			for i in 3:
				var px := fposmod(float(seed_val * 13 + i * 37), 100.0) / 100.0
				var py := fposmod(float(seed_val * 29 + i * 53), 100.0) / 100.0
				draw_circle(r.position + Vector2(px, py) * cell * 0.8 + Vector2(cell * 0.1, cell * 0.1), maxf(1.0, cell * 0.03), SAND_DOT)
		_:
			draw_rect(r, FLOOR_A if odd else FLOOR_B)
