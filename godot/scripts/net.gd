extends Node
## Autoload "Net": klient WebSocket serwera Pythona (`python -m bomberman serve`).
## Łączy się sam i ponawia połączenie co kilka sekund, więc serwer można uruchomić w dowolnej chwili.

signal connected(hello: Dictionary)
signal disconnected
signal message(msg: Dictionary)

const DEFAULT_URL := "ws://127.0.0.1:8765"
const RETRY_SECONDS := 2.0
# Powtórki i podsumowanie wyników mogą mieć kilka MB (domyślny bufor Godota to 64 KiB).
const BUFFER_BYTES := 16 * 1024 * 1024

var hello: Dictionary = {}
var enabled := true
var current_url: String = DEFAULT_URL

var _candidate_urls: Array[String] = []
var _url_idx := 0
var _ws: WebSocketPeer
var _last_state := WebSocketPeer.STATE_CLOSED
var _retry := 0.0


func _ready() -> void:
	if "--offline" in OS.get_cmdline_user_args():
		enabled = false
	_init_candidates()


func _get_file_url() -> String:
	if FileAccess.file_exists("res://server_url.txt"):
		var f := FileAccess.open("res://server_url.txt", FileAccess.READ)
		if f != null:
			var txt := f.get_as_text().strip_edges()
			if txt.begins_with("ws://") or txt.begins_with("wss://"):
				return txt
	return ""


func _init_candidates() -> void:
	_candidate_urls.clear()
	if OS.has_environment("BOMBERMAN_SERVER"):
		_candidate_urls.append(OS.get_environment("BOMBERMAN_SERVER").strip_edges())
	var file_url := _get_file_url()
	if file_url != "" and not _candidate_urls.has(file_url):
		_candidate_urls.append(file_url)
	if not _candidate_urls.has("ws://127.0.0.1:8765"):
		_candidate_urls.append("ws://127.0.0.1:8765")
	if not _candidate_urls.has("ws://localhost:8765"):
		_candidate_urls.append("ws://localhost:8765")
	if _candidate_urls.size() > 0:
		current_url = _candidate_urls[_url_idx % _candidate_urls.size()]


func is_open() -> bool:
	return _ws != null and _ws.get_ready_state() == WebSocketPeer.STATE_OPEN


func send(msg: Dictionary) -> bool:
	if not is_open():
		return false
	_ws.send_text(JSON.stringify(msg))
	return true


func _process(delta: float) -> void:
	if not enabled:
		return
	if _ws == null:
		_retry -= delta
		if _retry <= 0.0:
			_open()
		return
	_ws.poll()
	var state := _ws.get_ready_state()
	if state == WebSocketPeer.STATE_OPEN:
		while _ws.get_available_packet_count() > 0:
			var data: Variant = JSON.parse_string(_ws.get_packet().get_string_from_utf8())
			if typeof(data) != TYPE_DICTIONARY:
				continue
			if data.get("type", "") == "hello":
				hello = data
				connected.emit(data)
			message.emit(data)
	elif state == WebSocketPeer.STATE_CLOSED:
		var was_open := _last_state == WebSocketPeer.STATE_OPEN
		_ws = null
		_retry = RETRY_SECONDS
		_url_idx += 1
		if was_open:
			hello = {}
			disconnected.emit()
	_last_state = state


func _open() -> void:
	_init_candidates()
	if _candidate_urls.size() > 0:
		current_url = _candidate_urls[_url_idx % _candidate_urls.size()]
	_ws = WebSocketPeer.new()
	_ws.inbound_buffer_size = BUFFER_BYTES
	_ws.outbound_buffer_size = 1024 * 1024
	if _ws.connect_to_url(current_url) != OK:
		_ws = null
		_retry = RETRY_SECONDS
		_url_idx += 1
	_last_state = WebSocketPeer.STATE_CONNECTING
