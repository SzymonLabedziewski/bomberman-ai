extends Node
## Autoload "AppState": ustawienia z menu i dane przekazywane między scenami.
##
## Argumenty po "--" w wierszu poleceń (do testów bez okna i do demo):
##   --replay=ŚCIEŻKA   od razu odtwarza powtórkę
##   --live=P1,P2[,P3,P4]  gra na żywo (2–4 graczy, max 2× human)
##   --physics          gra na żywo z pełną fizyką (tryb klasyczny)
##   --engine=E         realtime (domyślnie, płynny ruch) albo classic (tury)
##   --floor=F          podłoże w trybie realtime: grass, ice, sand, mixed
##   --powerups         nagrody ze skrzyń w trybie realtime
##   --tps=N            prędkość (ticki na sekundę)
##   --autoquit         zamyka grę po końcu powtórki albo gry
##   --offline          nie łączy się z serwerem
##   --dev              włącza tryb developera w menu
##   --results[=PLIK]   od razu otwiera ekran wyników (domyślnie ../results/summary.json)
##   --tournament=P1,P2 na ekranie wyników od razu zaczyna turniej na żywo

const MOCK_REPLAY := "res://mock/replay.json"
const SUMMARY_FILE := "../results/summary.json"
const SETTINGS_PATH := "user://settings.json"

const DEFAULT_LIVE := {
	"p1": "human",
	"p2": "planner",
	"players": ["human", "planner"],
	"seed": 1,
	"tps": 6.0,
	"width": 9,
	"height": 9,
	"box_density": 0.4,
	"bomb_timer": 5,
	"bomb_radius": 2,
	"physics": {"kick": false, "knockback": false, "moving_obstacles": false},
	"custom_grid": [],
	"custom_walls": [],
	# tryb czasu rzeczywistego: "realtime" (płynny ruch) albo "classic" (tury)
	"engine": "realtime",
	"floor": "grass",          # grass | ice | sand | mixed (custom, gdy narysowano własne podłoże)
	"custom_floor": [],
	"powerups": {"enabled": false, "rate": 0.3, "kinds": ["bomb_up", "fire_up", "speed_up", "kick", "throw"]},
}

var mode := "replay"
var replay: Dictionary = {}
var live: Dictionary = DEFAULT_LIVE.duplicate(true)

var cli_replay := ""
var cli_live := false
var cli_tps := 0.0
var cli_results := false
var cli_tournament: PackedStringArray = []
var results_file := ""
var autoquit := false
var dev_mode := false


func _ready() -> void:
	load_settings()
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--replay="):
			cli_replay = arg.trim_prefix("--replay=")
		elif arg.begins_with("--live="):
			var names := arg.trim_prefix("--live=").split(",")
			if names.size() >= 2 and names.size() <= 4:
				var arr: Array = []
				for n in names:
					arr.append(String(n))
				live["players"] = arr
				live["p1"] = arr[0]
				live["p2"] = arr[1]
				cli_live = true
		elif arg == "--physics":
			live["physics"] = {"kick": true, "knockback": true, "moving_obstacles": true}
		elif arg.begins_with("--engine="):
			live["engine"] = arg.trim_prefix("--engine=")
		elif arg.begins_with("--floor="):
			live["floor"] = arg.trim_prefix("--floor=")
		elif arg == "--powerups":
			live["powerups"]["enabled"] = true
		elif arg.begins_with("--tps="):
			cli_tps = float(arg.trim_prefix("--tps="))
			live["tps"] = cli_tps
		elif arg == "--dev":
			dev_mode = true
		elif arg == "--autoquit":
			autoquit = true
		elif arg == "--results" or arg.begins_with("--results="):
			cli_results = true
			results_file = arg.trim_prefix("--results").trim_prefix("=")
		elif arg.begins_with("--tournament="):
			cli_tournament = arg.trim_prefix("--tournament=").split(",")
			cli_results = true


## Zapisuje bieżące ustawienia do user://settings.json.
func save_settings() -> void:
	var payload := {
		"live": live,
		"dev_mode": dev_mode,
	}
	var f := FileAccess.open(SETTINGS_PATH, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(payload, "\t"))


## Wczytuje zapisane ustawienia z user://settings.json (jeśli plik istnieje).
func load_settings() -> void:
	if not FileAccess.file_exists(SETTINGS_PATH):
		return
	var raw: Variant = JSON.parse_string(FileAccess.get_file_as_string(SETTINGS_PATH))
	if typeof(raw) != TYPE_DICTIONARY:
		return
	if raw.has("dev_mode"):
		dev_mode = bool(raw["dev_mode"])
	var saved_live: Variant = raw.get("live")
	if typeof(saved_live) == TYPE_DICTIONARY:
		for k in DEFAULT_LIVE:
			if saved_live.has(k):
				if k == "physics" and typeof(saved_live[k]) == TYPE_DICTIONARY:
					var phys: Dictionary = DEFAULT_LIVE["physics"].duplicate()
					for pk in phys:
						if saved_live[k].has(pk):
							phys[pk] = bool(saved_live[k][pk])
					live["physics"] = phys
				elif k == "powerups" and typeof(saved_live[k]) == TYPE_DICTIONARY:
					var pu: Dictionary = DEFAULT_LIVE["powerups"].duplicate(true)
					for pk in pu:
						if saved_live[k].has(pk):
							pu[pk] = saved_live[k][pk]
					live["powerups"] = pu
				else:
					live[k] = saved_live[k]
	_normalize_players()


## Ujednolica `players` z legacy `p1`/`p2` (2–4 nazw).
func _normalize_players() -> void:
	var arr: Array = []
	if live.has("players") and live["players"] is Array and (live["players"] as Array).size() >= 2:
		for n in live["players"]:
			arr.append(str(n))
	else:
		arr = [str(live.get("p1", "human")), str(live.get("p2", "planner"))]
	while arr.size() > 4:
		arr.pop_back()
	while arr.size() < 2:
		arr.append("planner")
	live["players"] = arr
	live["p1"] = arr[0]
	live["p2"] = arr[1]


## Przywraca domyślne ustawienia rozgrywki i zapisuje je na dysku.
func reset_live_to_defaults() -> void:
	live = DEFAULT_LIVE.duplicate(true)
	save_settings()


## Ścieżka do summary.json z eksperymentów (względem folderu projektu Godota).
func summary_path() -> String:
	var path := results_file if results_file != "" else SUMMARY_FILE
	if path.begins_with("res://") or path.begins_with("user://") or path.is_absolute_path():
		return path
	return ProjectSettings.globalize_path("res://").path_join(path).simplify_path()


## Wczytuje powtórkę z pliku JSON. Zwraca pusty tekst albo opis błędu.
func load_replay_file(path: String) -> String:
	if not FileAccess.file_exists(path):
		return "Nie ma pliku: %s" % path
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if typeof(data) != TYPE_DICTIONARY or not data.has("frames") or data["frames"].is_empty():
		return "To nie jest plik powtórki: %s" % path
	set_replay(data)
	return ""


func set_replay(data: Dictionary) -> void:
	replay = data
	mode = "replay"


func start_live(settings: Dictionary) -> void:
	for k in settings:
		live[k] = settings[k]
	_normalize_players()
	mode = "live"
	save_settings()
