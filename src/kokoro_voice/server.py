import hmac
import json
import os
import queue
import re
import secrets
import signal
import socket
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import soundfile as sf
from kokoro import KPipeline

from .pronunciations import apply_pronunciations

SAMPLE_RATE = 24000
SETTINGS_PATH = Path.home() / ".kokoro-tts" / "settings.json"
SOCKET_PATH = Path(
    os.environ.get("KOKORO_SOCK") or Path.home() / ".kokoro-tts" / "kokoro.sock"
)
TOKEN_PATH = Path(
    os.environ.get("KOKORO_TOKEN") or Path.home() / ".kokoro-tts" / "token"
)
HTTP_HOST = "127.0.0.1"
HTTP_PORT = int(os.environ.get("KOKORO_HTTP_PORT") or "18765")
MAX_REQUEST_BYTES = 1_000_000  # one request line; a full reply is far smaller
DEFAULTS = {
    "voice": "af_heart",
    "speed": 1.0,
    "muted": False,
    "mode": "summary",
    "voice_sources": {},
}
MODES = ("summary", "full")
SUMMARY_FALLBACK_CHARS = 300
FULL_MAX_CHARS = 6000
AFPLAY = "/usr/bin/afplay"

VOICES = {
    "American English (female)": [
        "af_heart",
        "af_alloy",
        "af_aoede",
        "af_bella",
        "af_jessica",
        "af_kore",
        "af_nicole",
        "af_nova",
        "af_river",
        "af_sarah",
        "af_sky",
    ],
    "American English (male)": [
        "am_adam",
        "am_echo",
        "am_eric",
        "am_fenrir",
        "am_liam",
        "am_michael",
        "am_onyx",
        "am_puck",
        "am_santa",
    ],
    "British English (female)": ["bf_alice", "bf_emma", "bf_isabella", "bf_lily"],
    "British English (male)": ["bm_daniel", "bm_fable", "bm_george", "bm_lewis"],
}
ALL_VOICES = [v for vs in VOICES.values() for v in vs]

state = {"pipelines": {}}
play_lock = threading.Lock()
current_player = None
paused = False
pause_event = threading.Event()
pause_event.set()  # set = running (not paused)

HISTORY_MAXLEN = 10
HISTORY_PREVIEW_CHARS = 80
history: deque = deque(maxlen=HISTORY_MAXLEN)
history_lock = threading.Lock()
_history_next_id = 0

# Runtime-only auto-mute reasons (never persisted into settings.json)
auto_muted_reasons: set[str] = set()
auto_mute_lock = threading.Lock()


def is_effectively_muted(settings: dict) -> bool:
    """Return True if manual mute is on or any runtime auto-mute reason is active."""
    with auto_mute_lock:
        has_auto = bool(auto_muted_reasons)
    return bool(settings.get("muted")) or has_auto


# ---------- settings ----------
def load_settings() -> dict:
    try:
        return {**DEFAULTS, **json.loads(SETTINGS_PATH.read_text())}
    except Exception:
        return dict(DEFAULTS)


def save_settings(s: dict):
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(s, indent=2))


# ---------- model ----------
def get_pipeline(voice: str) -> KPipeline:
    lang = voice[0]  # 'a' American, 'b' British
    if lang not in state["pipelines"]:
        base = next(iter(state["pipelines"].values()), None)
        state["pipelines"][lang] = KPipeline(
            lang_code=lang,
            repo_id="hexgrad/Kokoro-82M",
            model=base.model if base else True,  # share weights between languages
        )
    return state["pipelines"][lang]


# ---------- speech ----------
def clean_text(text: str) -> str:
    """Strip markdown so it sounds natural when spoken."""
    text = re.sub(r"```.*?```", " code block omitted. ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "link", text)
    text = re.sub(r"^\s*[#>*\-|]+\s*", "", text, flags=re.M)
    text = re.sub(r"[*_~|]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return apply_pronunciations(text)


def _send_signal(player, sig):
    if hasattr(player, "send_signal"):
        player.send_signal(sig)
    else:
        os.kill(player.pid, sig)


def stop_playback():
    global paused
    was_paused = paused
    paused = False
    pause_event.set()
    if current_player and current_player.poll() is None:
        if was_paused:
            try:
                _send_signal(current_player, signal.SIGCONT)
            except OSError:
                pass
        current_player.terminate()


def pause_playback() -> bool:
    """Pause active playback and hold queued chunks. Returns True if state changed."""
    global paused
    with play_lock:
        if paused:
            return False
        paused = True
        pause_event.clear()
        if current_player and current_player.poll() is None:
            try:
                _send_signal(current_player, signal.SIGSTOP)
            except OSError:
                pass
        return True


def resume_playback() -> bool:
    """Resume paused playback and queued chunks. Returns True if state changed."""
    global paused
    with play_lock:
        if not paused:
            return False
        paused = False
        pause_event.set()
        if current_player and current_player.poll() is None:
            try:
                _send_signal(current_player, signal.SIGCONT)
            except OSError:
                pass
        return True


def toggle_pause() -> bool:
    """Toggle paused state. Returns the new paused state."""
    with play_lock:
        currently_paused = paused
    if currently_paused:
        resume_playback()
        return False
    pause_playback()
    return True


def split_chunks(text: str, min_len: int = 50, max_len: int = 250) -> list[str]:
    """Split into sentence-sized chunks. Tiny sentences are merged (avoids choppy
    audio); very long ones are broken at commas. The first chunk stays short so
    playback starts quickly."""
    sentences = re.split(r"(?<=[.!?:;])\s+", text)
    pieces = []
    for sent in sentences:
        while len(sent) > max_len:
            cut = sent.rfind(", ", 0, max_len)
            cut = cut + 1 if cut > min_len else max_len
            pieces.append(sent[:cut].strip())
            sent = sent[cut:].strip()
        if sent:
            pieces.append(sent)
    chunks, buf = [], ""
    for piece in pieces:
        buf = f"{buf} {piece}".strip()
        if len(buf) >= min_len:
            chunks.append(buf)
            buf = ""
    if buf:
        if chunks and len(buf) < min_len:
            chunks[-1] += " " + buf
        else:
            chunks.append(buf)
    return chunks


# ---------- queued engine ----------
# pending : chunks of text waiting to be turned into audio (FIFO across ALL requests)
# audio_q : finished audio files waiting to be played (never more than MAX_READY)
# slots   : a slot is taken before generating a chunk and freed when that chunk
#           starts playing, so generation only resumes when the buffer drops to 4.
MAX_READY = 5
pending: deque = deque()
pending_cond = threading.Condition()
audio_q: queue.Queue = queue.Queue()
slots = threading.Semaphore(MAX_READY)
epoch = 0  # bumped by the stop command to invalidate everything queued so far


def producer_loop(stop_event: threading.Event | None = None):
    while stop_event is None or not stop_event.is_set():
        with pending_cond:
            while not pending:
                if stop_event is not None and stop_event.is_set():
                    return
                pending_cond.wait(timeout=0.1 if stop_event is not None else None)
            ep, chunk, voice, speed = pending.popleft()
        slots.acquire()  # blocks while 5 audio files are already waiting
        if ep != epoch or (stop_event is not None and stop_event.is_set()):
            slots.release()
            continue
        try:
            t0 = time.perf_counter()
            parts = [
                a
                for _, _, a in get_pipeline(voice)(
                    chunk, voice=voice, speed=speed, split_pattern=None
                )
            ]
            if not parts or ep != epoch:
                slots.release()
                continue
            f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
            sf.write(f, np.concatenate(parts), SAMPLE_RATE, format="WAV")
            f.close()
            audio_q.put((ep, f.name))
            print(
                f"generated {len(chunk)} chars in {time.perf_counter() - t0:.2f}s "
                f"(ready={audio_q.qsize()}, pending={len(pending)})"
            )
        except Exception as e:
            slots.release()
            print("generation failed:", e)


def player_loop():
    global current_player
    while True:
        ep, path = audio_q.get()
        slots.release()  # one slot free again -> producer may generate the next chunk
        while True:
            with play_lock:
                if ep != epoch:
                    os.unlink(path)
                    path = None
                    break
                if not paused:
                    current_player = subprocess.Popen([AFPLAY, path])
                    break
            pause_event.wait()
        if path is None:
            continue
        current_player.wait()
        os.unlink(path)


def _record_history(text: str, chunks: list[str], voice: str, speed: float):
    global _history_next_id
    with history_lock:
        _history_next_id += 1
        history.appendleft(
            {
                "id": _history_next_id,
                "text": text,
                "chunks": list(chunks),
                "voice": voice,
                "speed": speed,
                "timestamp": time.time(),
            }
        )


def _enqueue_chunks(chunks: list[str], voice: str, speed: float) -> int:
    with pending_cond:
        for c in chunks:
            pending.append((epoch, c, voice, speed))
        pending_cond.notify()
    return len(chunks)


def enqueue(text: str, voice: str, speed: float, record_history: bool = True):
    chunks = split_chunks(clean_text(text))
    if record_history and chunks:
        _record_history(text, chunks, voice, speed)
    return _enqueue_chunks(chunks, voice, speed)


def _drain_audio_queue():
    while True:  # drop audio that was generated but not yet played
        try:
            _, path = audio_q.get_nowait()
        except queue.Empty:
            break
        slots.release()
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def clear_queue():
    """Drop all pending and pre-generated chunks while letting current_player finish."""
    global epoch
    with pending_cond:
        epoch += 1
        pending.clear()
    _drain_audio_queue()


def clear_all():
    global epoch
    with pending_cond:
        epoch += 1
        pending.clear()
    with play_lock:
        stop_playback()
    _drain_audio_queue()


SPEAK_TAG = re.compile(r"<speak>(.*?)</speak>", re.S | re.I)


def pick_text(reply: str, mode: str) -> str:
    """summary: the <speak> block, else the opening of the reply.
    full: the whole reply as shown, including the <speak> summary at the end."""
    m = SPEAK_TAG.search(reply)
    if mode == "summary":
        if m and m.group(1).strip():
            return m.group(1).strip()
        text = clean_text(SPEAK_TAG.sub("", reply))
        if len(text) <= SUMMARY_FALLBACK_CHARS:
            return text
        cut = text[:SUMMARY_FALLBACK_CHARS]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        return cut[: end + 1] if end > 80 else cut
    body = SPEAK_TAG.sub("", reply).strip()
    summary = m.group(1).strip() if m else ""
    if len(body) > FULL_MAX_CHARS:  # keep the summary even when the body is cut
        body = body[:FULL_MAX_CHARS]
    return f"{body}\n\n{summary}" if summary else body


# ---------- commands (one JSON object per line over the socket) ----------
def _speed(value, fallback):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return max(0.5, min(2.5, float(value)))
    return fallback


def resolve_voice(args: dict, settings: dict, source: str | None = None) -> str:
    """Resolve the voice for a request.

    Precedence:
      1. Explicit valid ``args['voice']``
      2. Valid ``settings['voice_sources'][source]``
      3. Valid ``settings['voice']`` (else ``DEFAULTS['voice']``)
    """
    explicit = args.get("voice")
    if explicit in ALL_VOICES:
        return explicit
    voice_sources = settings.get("voice_sources")
    if source and isinstance(voice_sources, dict):
        mapped = voice_sources.get(source)
        if mapped in ALL_VOICES:
            return mapped
    fallback = settings.get("voice")
    return fallback if fallback in ALL_VOICES else DEFAULTS["voice"]


def _text(args) -> str:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("'text' (string) is required")
    return text


def cmd_speak(args):
    """Queue text to be spoken in order, never interrupting. Optional voice, speed,
    source, force (speak even if muted)."""
    text = _text(args)
    s = load_settings()
    if is_effectively_muted(s) and not args.get("force"):
        return {"status": "muted"}
    source = args.get("source") if isinstance(args.get("source"), str) else None
    voice = resolve_voice(args, s, source=source)
    speed = _speed(args.get("speed"), s["speed"])
    n = enqueue(text, voice, speed)
    return {"status": "queued", "chunks": n, "voice": voice, "speed": speed}


def cmd_reply(args):
    """Called by the IDE hook with the agent's full reply; the saved 'mode'
    preference decides what actually gets spoken."""
    reply = _text(args)
    s = load_settings()
    if is_effectively_muted(s):
        return {"status": "muted"}
    text = pick_text(reply, s["mode"])
    if not text.strip():
        return {"status": "empty"}
    source = args.get("source") if isinstance(args.get("source"), str) else "reply"
    voice = resolve_voice(args, s, source=source)
    n = enqueue(text, voice, s["speed"])
    return {"status": "queued", "mode": s["mode"], "chunks": n, "voice": voice}


def cmd_stop(args):
    """Stop playback and clear everything queued."""
    clear_all()
    return {"status": "stopped"}


def cmd_clear_queue(args):
    """Drop queued chunks while letting the currently playing sentence finish."""
    clear_queue()
    return {"status": "cleared"}


def cmd_pause(args):
    changed = pause_playback()
    return {"status": "paused", "paused": True, "changed": changed}


def cmd_resume(args):
    changed = resume_playback()
    return {"status": "resumed", "paused": False, "changed": changed}


def cmd_toggle_pause(args):
    is_paused = toggle_pause()
    return {"status": "paused" if is_paused else "resumed", "paused": is_paused}


def _preview(text: str, max_chars: int = HISTORY_PREVIEW_CHARS) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= max_chars:
        return flat
    return flat[: max_chars - 1].rstrip() + "…"


def cmd_history(args):
    with history_lock:
        items = [
            {
                "index": i,
                "id": entry["id"],
                "preview": _preview(entry["text"]),
                "chunks": len(entry["chunks"]),
                "voice": entry["voice"],
                "speed": entry["speed"],
                "timestamp": entry["timestamp"],
            }
            for i, entry in enumerate(history)
        ]
    return {"items": items}


def cmd_replay(args):
    s = load_settings()
    force = args.get("force", True)
    if is_effectively_muted(s) and not force:
        return {"status": "muted"}
    index = args.get("index", 0)
    if not isinstance(index, int) or isinstance(index, bool) or index < 0:
        raise ValueError("'index' must be a non-negative integer")
    with history_lock:
        if not history:
            return {"status": "empty"}
        if index >= len(history):
            raise ValueError(
                f"history index {index} out of range (0..{len(history) - 1})"
            )
        entry = history[index]
        chunks = list(entry["chunks"])
        entry_id = entry["id"]
    chunk_offset = args.get("chunk_offset")
    if chunk_offset is not None:
        if not isinstance(chunk_offset, int) or isinstance(chunk_offset, bool):
            raise ValueError("'chunk_offset' must be an integer")
        if chunk_offset < 0:
            start = max(0, len(chunks) + chunk_offset)
        else:
            if chunk_offset >= len(chunks):
                raise ValueError(
                    f"chunk_offset {chunk_offset} out of range (0..{len(chunks) - 1})"
                )
            start = chunk_offset
        chunks = chunks[start:]
    if args.get("interrupt"):
        clear_all()
    source = args.get("source") if isinstance(args.get("source"), str) else None
    voice = resolve_voice(args, s, source=source)
    speed = _speed(args.get("speed"), s["speed"])
    n = _enqueue_chunks(chunks, voice, speed)
    return {
        "status": "replaying",
        "index": index,
        "id": entry_id,
        "chunks": n,
        "voice": voice,
        "speed": speed,
    }


def cmd_queue(args):
    return {
        "pending_chunks": len(pending),
        "ready_audio": audio_q.qsize(),
        "max_ready": MAX_READY,
        "paused": paused,
    }


def cmd_auto_mute_set(args):
    """Set or clear a runtime auto-mute reason without modifying settings.json."""
    reason = args.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("'reason' (non-empty string) is required")
    active = args.get("active")
    if not isinstance(active, bool):
        raise ValueError("'active' (boolean) is required")
    reason = reason.strip()
    with auto_mute_lock:
        if active:
            auto_muted_reasons.add(reason)
        else:
            auto_muted_reasons.discard(reason)
        reasons = sorted(auto_muted_reasons)
    if active:
        clear_all()
    s = load_settings()
    return {
        "auto_muted_reasons": reasons,
        "effective_muted": bool(s.get("muted")) or bool(reasons),
    }


def cmd_settings_get(args):
    s = load_settings()
    with auto_mute_lock:
        reasons = sorted(auto_muted_reasons)
    return {
        **s,
        "auto_muted_reasons": reasons,
        "effective_muted": bool(s.get("muted")) or bool(reasons),
        "voices": VOICES,
    }


def cmd_settings_set(args):
    s = load_settings()
    if args.get("voice") in ALL_VOICES:
        s["voice"] = args["voice"]
    s["speed"] = _speed(args.get("speed"), s["speed"])
    if isinstance(args.get("muted"), bool):
        s["muted"] = args["muted"]
    if args.get("mode") in MODES:
        s["mode"] = args["mode"]
    if isinstance(args.get("voice_sources"), dict):
        sources = (
            dict(s.get("voice_sources"))
            if isinstance(s.get("voice_sources"), dict)
            else {}
        )
        for src, v in args["voice_sources"].items():
            if not isinstance(src, str) or not src.strip():
                continue
            if v in (None, ""):
                sources.pop(src, None)
            elif v in ALL_VOICES:
                sources[src] = v
        s["voice_sources"] = sources
    save_settings(s)
    if args.get("muted") is True:
        clear_all()
    return s


def cmd_health(args):
    return {}


COMMANDS = {
    "reply": cmd_reply,
    "speak": cmd_speak,
    "stop": cmd_stop,
    "clear_queue": cmd_clear_queue,
    "pause": cmd_pause,
    "resume": cmd_resume,
    "toggle_pause": cmd_toggle_pause,
    "history": cmd_history,
    "replay": cmd_replay,
    "queue": cmd_queue,
    "settings_get": cmd_settings_get,
    "settings_set": cmd_settings_set,
    "auto_mute_set": cmd_auto_mute_set,
    "health": cmd_health,
}


def dispatch(line: bytes) -> dict:
    try:
        req = json.loads(line)
        if not isinstance(req, dict):
            raise ValueError("request must be a JSON object")
        cmd = req.pop("cmd", None)
        if cmd not in COMMANDS:
            raise ValueError(f"unknown cmd {cmd!r}; expected one of {sorted(COMMANDS)}")
        return {"ok": True, **COMMANDS[cmd](req)}
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    except Exception as e:
        print(f"command failed: {e!r}")
        return {"ok": False, "error": f"internal error: {e}"}


# ---------- socket server ----------
class Handler(socketserver.StreamRequestHandler):
    timeout = 10  # drop idle / stuck clients

    def handle(self):
        try:
            while True:
                line = self.rfile.readline(MAX_REQUEST_BYTES + 1)
                if not line:
                    return
                if len(line) > MAX_REQUEST_BYTES:
                    self.reply({"ok": False, "error": "request too large"})
                    return
                if line.strip():
                    self.reply(dispatch(line))
        except OSError:  # timeout or client went away
            return

    def reply(self, resp: dict):
        self.wfile.write(json.dumps(resp).encode() + b"\n")
        self.wfile.flush()


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


# ---------- loopback HTTP server (Chrome extension) ----------
def load_or_create_token(path: Path = TOKEN_PATH) -> str:
    """Load the Bearer token from `path` (0600), creating one if missing/empty."""
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    try:
        existing = path.read_text().strip()
    except FileNotFoundError:
        existing = ""
    if existing:
        os.chmod(path, 0o600)
        return existing
    token = secrets.token_urlsafe(32)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (token + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)
    return token


class KokoroHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_http_handler(token: str) -> type[BaseHTTPRequestHandler]:
    class KokoroHTTPHandler(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, format, *args):  # noqa: A002
            return

        def _send_json(self, status: int, payload: dict):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            auth = self.headers.get("Authorization", "")
            scheme, _, provided = auth.partition(" ")
            if scheme.lower() != "bearer" or not provided:
                return False
            return hmac.compare_digest(provided.strip(), token)

        def _require_auth(self) -> bool:
            if not self._authorized():
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return False
            return True

        def do_GET(self):  # noqa: N802
            if not self._require_auth():
                return
            route = urlsplit(self.path).path
            if route == "/health":
                self._send_json(200, {"ok": True, **cmd_health({})})
                return
            self._send_json(404, {"ok": False, "error": "not found"})

        def do_POST(self):  # noqa: N802
            if not self._require_auth():
                return
            route = urlsplit(self.path).path
            if route != "/speak":
                self._send_json(404, {"ok": False, "error": "not found"})
                return
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                self._send_json(411, {"ok": False, "error": "Content-Length required"})
                return
            try:
                length = int(raw_len)
            except ValueError:
                self._send_json(400, {"ok": False, "error": "invalid Content-Length"})
                return
            if length < 0:
                self._send_json(400, {"ok": False, "error": "invalid Content-Length"})
                return
            if length > MAX_REQUEST_BYTES:
                self._send_json(413, {"ok": False, "error": "request too large"})
                return
            body = self.rfile.read(length) if length else b"{}"
            try:
                req = json.loads(body)
                if not isinstance(req, dict):
                    raise ValueError("request must be a JSON object")
                resp = cmd_speak(req)
            except ValueError as e:
                self._send_json(400, {"ok": False, "error": str(e)})
                return
            except Exception as e:
                print(f"http command failed: {e!r}")
                self._send_json(500, {"ok": False, "error": f"internal error: {e}"})
                return
            self._send_json(200, {"ok": True, **resp})

        def do_OPTIONS(self):  # noqa: N802
            self._send_json(405, {"ok": False, "error": "method not allowed"})

    return KokoroHTTPHandler


def start_http_server(
    token: str, host: str = HTTP_HOST, port: int = HTTP_PORT
) -> tuple[KokoroHTTPServer, threading.Thread]:
    if host != "127.0.0.1":
        raise ValueError(f"HTTP listener must bind strictly to 127.0.0.1, got {host!r}")
    http_server = KokoroHTTPServer((host, port), make_http_handler(token))
    thread = threading.Thread(
        target=http_server.serve_forever, daemon=True, name="kokoro-http"
    )
    thread.start()
    return http_server, thread


def remove_stale_socket(path: Path):
    """Remove a socket left behind by a crash; refuse to start if one is live."""
    try:
        st = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(st.st_mode):
        sys.exit(f"{path} exists and is not a socket; refusing to remove it")
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    probe.settimeout(1)
    try:
        probe.connect(str(path))
    except OSError:
        path.unlink()  # nobody listening
        print(f"removed stale socket {path}")
        return
    finally:
        probe.close()
    sys.exit(f"another Kokoro service is already listening on {path}")


def bind(path: Path) -> Server:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    remove_stale_socket(path)
    old = os.umask(0o177)  # socket file is created 0600: this user only
    try:
        server = Server(str(path), Handler)
    finally:
        os.umask(old)
    os.chmod(path, 0o600)
    return server


def main():
    t0 = time.perf_counter()
    voice = load_settings()["voice"]
    list(get_pipeline(voice)("Warm up.", voice=voice))
    print(f"Model loaded + warmed up in {time.perf_counter() - t0:.2f}s")

    server = bind(SOCKET_PATH)
    inode = SOCKET_PATH.stat().st_ino
    token = load_or_create_token(TOKEN_PATH)
    http_server, _ = start_http_server(token, HTTP_HOST, HTTP_PORT)
    threading.Thread(target=producer_loop, daemon=True).start()
    threading.Thread(target=player_loop, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # launchd stop -> clean exit
    print(f"listening on {SOCKET_PATH}")
    print(f"http listening on http://{HTTP_HOST}:{http_server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http_server.shutdown()
        http_server.server_close()
        server.server_close()
        with play_lock:
            stop_playback()
        try:  # only remove the socket if it is still ours
            if SOCKET_PATH.stat().st_ino == inode:
                SOCKET_PATH.unlink()
        except FileNotFoundError:
            pass
        print("stopped")


if __name__ == "__main__":
    main()
