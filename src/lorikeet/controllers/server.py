import hmac
import json
import os
import queue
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

from ..models import settings as _settings_model
from ..models.pronunciations import apply_pronunciations
from ..models.settings import (
    ALL_VOICES,
    CJK_HAN_DEFAULTS,
    CJK_MODES,
    DEFAULTS,
    JA_VOICES,
    MODES,
    SETTINGS_PATH,
    VOICES,
    ZH_VOICES,
    assign_project_voice,
    normalize_project_path,
    resolve_lang_voice,
    resolve_voice,
)
from ..models.settings import clamp_speed as _speed
from ..models.text_processing import (
    FULL_MAX_CHARS,
    HISTORY_PREVIEW_CHARS,
    SPEAK_TAG,
    SUMMARY_FALLBACK_CHARS,
    clean_text,
    pick_text,
    segment_by_script,
    split_chunks,
    strip_cjk,
)
from ..models.text_processing import format_preview as _preview

from .cjk_setup import ensure_cjk_on_sys_path, is_ja_dict_installed

ensure_cjk_on_sys_path()

SAMPLE_RATE = 24000
SOCKET_PATH = Path(
    os.environ.get("LORIKEET_SOCK") or Path.home() / ".lorikeet" / "lorikeet.sock"
)
TOKEN_PATH = Path(
    os.environ.get("LORIKEET_TOKEN") or Path.home() / ".lorikeet" / "token"
)
HTTP_HOST = "127.0.0.1"
HTTP_PORT = int(os.environ.get("LORIKEET_HTTP_PORT") or "18765")
MAX_REQUEST_BYTES = 1_000_000  # one request line; a full reply is far smaller
AFPLAY = "/usr/bin/afplay"

state = {"pipelines": {}}
_unavailable_langs: set[str] = set()
_warned_cjk_langs: set[str] = set()
_CJK_PLACEHOLDERS = {
    "ja": "Japanese text",
    "zh": "Chinese text",
}
play_lock = threading.Lock()
current_player = None
current_meta: dict | None = None
paused = False
pause_event = threading.Event()
pause_event.set()  # set = running (not paused)

HISTORY_MAXLEN = 10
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
    return _settings_model.load_settings(SETTINGS_PATH)


def save_settings(s: dict):
    _settings_model.save_settings(s, SETTINGS_PATH)


# ---------- model ----------
def get_pipeline(voice: str) -> KPipeline:
    lang = voice[0]  # 'a' American, 'b' British, 'j' Japanese, 'z' Chinese
    if lang not in state["pipelines"]:
        base = next(iter(state["pipelines"].values()), None)
        state["pipelines"][lang] = KPipeline(
            lang_code=lang,
            repo_id="hexgrad/Kokoro-82M",
            model=base.model if base else True,  # share weights between languages
        )
    return state["pipelines"][lang]


def _warn_missing_cjk(lang_code: str, exc: Exception) -> None:
    _unavailable_langs.add(lang_code)
    if lang_code not in _warned_cjk_langs:
        _warned_cjk_langs.add(lang_code)
        extra = "misaki[ja]" if lang_code == "j" else "misaki[zh]"
        print(
            f"warning: CJK pipeline {lang_code!r} unavailable ({exc}); "
            f"install '{extra}' for native playback. Speaking placeholder instead."
        )


def _fallback_english_voice(voice: str) -> str:
    if voice and voice[0] in ("a", "b"):
        return voice
    return DEFAULTS["voice"]


def synthesize_chunk(
    chunk: str,
    voice: str,
    speed: float,
    settings: dict | None = None,
) -> list:
    """Synthesize a text chunk, honoring ``cjk_mode`` and ``cjk_han_default``."""
    s = settings if settings is not None else load_settings()
    cjk_mode = s.get("cjk_mode", DEFAULTS["cjk_mode"])
    if cjk_mode == "skip":
        cleaned = strip_cjk(chunk)
        if not cleaned:
            return []
        return [
            a
            for _, _, a in get_pipeline(voice)(
                cleaned, voice=voice, speed=speed, split_pattern=None
            )
            if a is not None and len(a) > 0
        ]

    han_default = s.get("cjk_han_default", DEFAULTS["cjk_han_default"])
    segments = segment_by_script(chunk, han_default=han_default)
    parts: list = []
    for lang, seg in segments:
        if not seg.strip():
            continue
        if lang in ("ja", "zh"):
            target_voice = resolve_lang_voice(lang, voice, s)
            lang_code = target_voice[0]
            if lang_code in _unavailable_langs:
                placeholder = _CJK_PLACEHOLDERS[lang]
                en_voice = _fallback_english_voice(voice)
                parts.extend(
                    a
                    for _, _, a in get_pipeline(en_voice)(
                        placeholder, voice=en_voice, speed=speed, split_pattern=None
                    )
                    if a is not None and len(a) > 0
                )
                continue
            try:
                pipe = get_pipeline(target_voice)
                seg_parts = [
                    a
                    for _, _, a in pipe(
                        seg, voice=target_voice, speed=speed, split_pattern=None
                    )
                    if a is not None and len(a) > 0
                ]
                parts.extend(seg_parts)
            except (
                ImportError,
                ModuleNotFoundError,
                AssertionError,
                RuntimeError,
            ) as exc:
                _warn_missing_cjk(lang_code, exc)
                placeholder = _CJK_PLACEHOLDERS[lang]
                en_voice = _fallback_english_voice(voice)
                parts.extend(
                    a
                    for _, _, a in get_pipeline(en_voice)(
                        placeholder, voice=en_voice, speed=speed, split_pattern=None
                    )
                    if a is not None and len(a) > 0
                )
        else:
            parts.extend(
                a
                for _, _, a in get_pipeline(voice)(
                    seg, voice=voice, speed=speed, split_pattern=None
                )
                if a is not None and len(a) > 0
            )
    return parts


# ---------- speech ----------
def _send_signal(player, sig):
    if hasattr(player, "send_signal"):
        player.send_signal(sig)
    else:
        os.kill(player.pid, sig)


def stop_playback():
    global paused, current_meta
    was_paused = paused
    paused = False
    current_meta = None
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


def _unpack_pending_item(item):
    if len(item) == 5:
        return item
    ep, chunk, voice, speed = item
    return ep, chunk, voice, speed, None


MODEL_MIN_SPEED = 0.75
MODEL_MAX_SPEED = 2.0


def split_speed(
    speed: float,
    min_model: float = MODEL_MIN_SPEED,
    max_model: float = MODEL_MAX_SPEED,
) -> tuple[float, float]:
    """Split a requested speed into (model_speed, afplay_rate).

    Keeps Kokoro inside its natural duration range and delegates anything
    beyond [min_model, max_model] to macOS ``afplay -r <rate> -q 1``.
    """
    target = float(speed)
    model_speed = max(min_model, min(max_model, target))
    rate = round(target / model_speed, 4)
    return model_speed, rate


def afplay_cmd(path: str, rate: float = 1.0) -> list[str]:
    """Build the ``afplay`` command, using rate scaling only when needed."""
    if abs(rate - 1.0) > 1e-3:
        return [AFPLAY, "-r", f"{rate:g}", "-q", "1", path]
    return [AFPLAY, path]


def _unpack_audio_item(item):
    if len(item) == 4:
        return item
    if len(item) == 3:
        ep, path, meta = item
        return ep, path, meta, 1.0
    ep, path = item
    return ep, path, None, 1.0


def producer_loop(stop_event: threading.Event | None = None):
    while stop_event is None or not stop_event.is_set():
        with pending_cond:
            while not pending:
                if stop_event is not None and stop_event.is_set():
                    return
                pending_cond.wait(timeout=0.1 if stop_event is not None else None)
            ep, chunk, voice, speed, meta = _unpack_pending_item(pending.popleft())
        slots.acquire()  # blocks while 5 audio files are already waiting
        if ep != epoch or (stop_event is not None and stop_event.is_set()):
            slots.release()
            continue
        try:
            t0 = time.perf_counter()
            model_speed, playback_rate = split_speed(speed)
            parts = synthesize_chunk(chunk, voice, model_speed)
            if not parts or ep != epoch:
                slots.release()
                continue
            f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
            sf.write(f, np.concatenate(parts), SAMPLE_RATE, format="WAV")
            f.close()
            audio_q.put((ep, f.name, meta, playback_rate))
            print(
                f"generated {len(chunk)} chars in {time.perf_counter() - t0:.2f}s "
                f"(ready={audio_q.qsize()}, pending={len(pending)})"
            )
        except Exception as e:
            slots.release()
            print("generation failed:", e)


def player_loop():
    global current_player, current_meta
    while True:
        ep, path, meta, rate = _unpack_audio_item(audio_q.get())
        slots.release()  # one slot free again -> producer may generate the next chunk
        proc = None
        while True:
            with play_lock:
                if ep != epoch:
                    os.unlink(path)
                    path = None
                    break
                if not paused:
                    proc = subprocess.Popen(afplay_cmd(path, rate))
                    current_player = proc
                    current_meta = meta
                    break
            pause_event.wait()
        if path is None:
            continue
        proc.wait()
        with play_lock:
            if current_player is proc:
                current_meta = None
        os.unlink(path)


def _record_history(
    text: str,
    chunks: list[str],
    voice: str,
    speed: float,
    project: str | None = None,
):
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
                "project": project,
                "timestamp": time.time(),
            }
        )


def _enqueue_chunks(
    chunks: list[str],
    voice: str,
    speed: float,
    metas: list[dict | None] | None = None,
) -> int:
    with pending_cond:
        for i, c in enumerate(chunks):
            meta = metas[i] if metas and i < len(metas) else None
            pending.append((epoch, c, voice, speed, meta))
        pending_cond.notify()
    return len(chunks)


def enqueue(
    text: str,
    voice: str,
    speed: float,
    record_history: bool = True,
    item_id: str | None = None,
    project: str | None = None,
):
    display_base = clean_text(text, apply_rules=False)
    if load_settings().get("cjk_mode", DEFAULTS["cjk_mode"]) == "skip":
        display_base = strip_cjk(display_base)
    display_chunks = split_chunks(display_base) if display_base else []
    speak_chunks = [apply_pronunciations(c) for c in display_chunks]
    metas = [
        {"item_id": item_id, "chunk_index": i, "text": dc}
        for i, dc in enumerate(display_chunks)
    ]
    if record_history and speak_chunks:
        _record_history(text, speak_chunks, voice, speed, project=project)
    return _enqueue_chunks(speak_chunks, voice, speed, metas=metas)


def _drain_audio_queue():
    while True:  # drop audio that was generated but not yet played
        try:
            _, path, _, _ = _unpack_audio_item(audio_q.get_nowait())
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


# ---------- commands (one JSON object per line over the socket) ----------
def _text(args) -> str:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("'text' (string) is required")
    return text


def _resolve_request_voice(
    args: dict, s: dict, source: str | None = None
) -> tuple[str, str | None]:
    raw_project = args.get("project") if isinstance(args.get("project"), str) else None
    project = normalize_project_path(raw_project)
    if (
        project
        and args.get("voice") not in ALL_VOICES
        and s.get("project_voice_auto", DEFAULTS["project_voice_auto"])
    ):
        manual = s.get("voice_projects")
        pinned = manual.get(project) if isinstance(manual, dict) else None
        auto_map = s.get("auto_project_voices")
        existing_auto = auto_map.get(project) if isinstance(auto_map, dict) else None
        if pinned not in ALL_VOICES and existing_auto not in ALL_VOICES:
            assign_project_voice(project, s)
            save_settings(s)
    voice = resolve_voice(args, s, source=source, project=project)
    return voice, project


def cmd_speak(args):
    """Queue text to be spoken in order, never interrupting. Optional voice, speed,
    source, project, item_id, force (speak even if muted)."""
    text = _text(args)
    s = load_settings()
    if is_effectively_muted(s) and not args.get("force"):
        return {"status": "muted"}
    source = args.get("source") if isinstance(args.get("source"), str) else None
    item_id = args.get("item_id") if isinstance(args.get("item_id"), str) else None
    voice, project = _resolve_request_voice(args, s, source=source)
    speed = _speed(args.get("speed"), s["speed"])
    kwargs = {"project": project} if project is not None else {}
    if item_id is not None:
        n = enqueue(text, voice, speed, item_id=item_id, **kwargs)
    else:
        n = enqueue(text, voice, speed, **kwargs)
    resp = {"status": "queued", "chunks": n, "voice": voice, "speed": speed}
    if project is not None:
        resp["project"] = project
    return resp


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
    voice, project = _resolve_request_voice(args, s, source=source)
    kwargs = {"project": project} if project is not None else {}
    n = enqueue(text, voice, s["speed"], **kwargs)
    resp = {"status": "queued", "mode": s["mode"], "chunks": n, "voice": voice}
    if project is not None:
        resp["project"] = project
    return resp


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
                "project": entry.get("project"),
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
    if args.get("cjk_mode") in CJK_MODES:
        s["cjk_mode"] = args["cjk_mode"]
    if args.get("cjk_han_default") in CJK_HAN_DEFAULTS:
        s["cjk_han_default"] = args["cjk_han_default"]
    if args.get("ja_voice") in JA_VOICES:
        s["ja_voice"] = args["ja_voice"]
    if args.get("zh_voice") in ZH_VOICES:
        s["zh_voice"] = args["zh_voice"]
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
    if isinstance(args.get("project_voice_auto"), bool):
        s["project_voice_auto"] = args["project_voice_auto"]
    if isinstance(args.get("voice_projects"), dict):
        projects = (
            dict(s.get("voice_projects"))
            if isinstance(s.get("voice_projects"), dict)
            else {}
        )
        for raw_proj, v in args["voice_projects"].items():
            proj = normalize_project_path(raw_proj)
            if not proj:
                continue
            if v in (None, ""):
                projects.pop(proj, None)
            elif v in ALL_VOICES:
                projects[proj] = v
        s["voice_projects"] = projects
    if args.get("clear_auto_project_voices") is True:
        s["auto_project_voices"] = {}
    elif isinstance(args.get("auto_project_voices"), dict):
        auto_projects = (
            dict(s.get("auto_project_voices"))
            if isinstance(s.get("auto_project_voices"), dict)
            else {}
        )
        for raw_proj, v in args["auto_project_voices"].items():
            proj = normalize_project_path(raw_proj)
            if not proj:
                continue
            if v in (None, ""):
                auto_projects.pop(proj, None)
            elif v in ALL_VOICES:
                auto_projects[proj] = v
        s["auto_project_voices"] = auto_projects
    save_settings(s)
    if args.get("muted") is True:
        clear_all()
    return s


def cmd_health(args):
    s = load_settings()
    with play_lock:
        is_playing = current_player is not None and current_player.poll() is None
        meta = dict(current_meta) if (is_playing and current_meta) else None
    with pending_cond:
        pending_count = len(pending)
        current_epoch = epoch
    return {
        "queue_depth": pending_count + audio_q.qsize(),
        "playing": is_playing,
        "paused": paused,
        "muted": is_effectively_muted(s),
        "stop_epoch": current_epoch,
        "current_item_id": meta.get("item_id") if meta else None,
        "current_chunk_index": meta.get("chunk_index") if meta else None,
        "current_text": meta.get("text") if meta else None,
    }


def cmd_reload_cjk(_args: dict) -> dict:
    """Re-scan the user-writable CJK directory and clear cached missing-lang flags."""
    ensure_cjk_on_sys_path()
    _unavailable_langs.discard("j")
    _unavailable_langs.discard("z")
    _warned_cjk_langs.discard("j")
    _warned_cjk_langs.discard("z")
    return {"ja_dict_installed": is_ja_dict_installed()}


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
    "reload_cjk": cmd_reload_cjk,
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


class LorikeetHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_http_handler(token: str) -> type[BaseHTTPRequestHandler]:
    class LorikeetHTTPHandler(BaseHTTPRequestHandler):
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
            if route == "/voices":
                s = load_settings()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "voices": VOICES,
                        "default_voice": s.get("voice", DEFAULTS["voice"]),
                    },
                )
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

    return LorikeetHTTPHandler


def start_http_server(
    token: str, host: str = HTTP_HOST, port: int = HTTP_PORT
) -> tuple[LorikeetHTTPServer, threading.Thread]:
    if host != "127.0.0.1":
        raise ValueError(f"HTTP listener must bind strictly to 127.0.0.1, got {host!r}")
    http_server = LorikeetHTTPServer((host, port), make_http_handler(token))
    thread = threading.Thread(
        target=http_server.serve_forever, daemon=True, name="lorikeet-http"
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
    sys.exit(f"another Lorikeet service is already listening on {path}")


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
