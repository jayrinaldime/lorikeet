import json
import os
import queue
import re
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
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

from pronunciations import apply_pronunciations

SAMPLE_RATE = 24000
SETTINGS_PATH = Path.home() / ".kokoro-tts" / "settings.json"
SOCKET_PATH = Path(
    os.environ.get("KOKORO_SOCK") or Path.home() / ".kokoro-tts" / "kokoro.sock"
)
MAX_REQUEST_BYTES = 1_000_000  # one request line; a full reply is far smaller
DEFAULTS = {"voice": "af_heart", "speed": 1.0, "muted": False, "mode": "summary"}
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


def stop_playback():
    if current_player and current_player.poll() is None:
        current_player.terminate()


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


def producer_loop():
    while True:
        with pending_cond:
            while not pending:
                pending_cond.wait()
            ep, chunk, voice, speed = pending.popleft()
        slots.acquire()  # blocks while 5 audio files are already waiting
        if ep != epoch:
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
        with play_lock:
            if ep != epoch:
                os.unlink(path)
                continue
            current_player = subprocess.Popen([AFPLAY, path])
        current_player.wait()
        os.unlink(path)


def enqueue(text: str, voice: str, speed: float):
    chunks = split_chunks(clean_text(text))
    with pending_cond:
        for c in chunks:
            pending.append((epoch, c, voice, speed))
        pending_cond.notify()
    return len(chunks)


def clear_all():
    global epoch
    with pending_cond:
        epoch += 1
        pending.clear()
    with play_lock:
        stop_playback()
    while True:  # drop audio that was generated but not yet played
        try:
            _, path = audio_q.get_nowait()
        except queue.Empty:
            break
        slots.release()
        os.unlink(path)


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


def _text(args) -> str:
    text = args.get("text")
    if not isinstance(text, str):
        raise ValueError("'text' (string) is required")
    return text


def cmd_speak(args):
    """Queue text to be spoken in order, never interrupting. Optional voice, speed,
    force (speak even if muted)."""
    text = _text(args)
    s = load_settings()
    if s["muted"] and not args.get("force"):
        return {"status": "muted"}
    voice = args.get("voice") if args.get("voice") in ALL_VOICES else s["voice"]
    speed = _speed(args.get("speed"), s["speed"])
    n = enqueue(text, voice, speed)
    return {"status": "queued", "chunks": n, "voice": voice, "speed": speed}


def cmd_reply(args):
    """Called by the IDE hook with the agent's full reply; the saved 'mode'
    preference decides what actually gets spoken."""
    reply = _text(args)
    s = load_settings()
    if s["muted"]:
        return {"status": "muted"}
    text = pick_text(reply, s["mode"])
    if not text.strip():
        return {"status": "empty"}
    n = enqueue(text, s["voice"], s["speed"])
    return {"status": "queued", "mode": s["mode"], "chunks": n}


def cmd_stop(args):
    """Stop playback and clear everything queued."""
    clear_all()
    return {"status": "stopped"}


def cmd_queue(args):
    return {
        "pending_chunks": len(pending),
        "ready_audio": audio_q.qsize(),
        "max_ready": MAX_READY,
    }


def cmd_settings_get(args):
    return {**load_settings(), "voices": VOICES}


def cmd_settings_set(args):
    s = load_settings()
    if args.get("voice") in ALL_VOICES:
        s["voice"] = args["voice"]
    s["speed"] = _speed(args.get("speed"), s["speed"])
    if isinstance(args.get("muted"), bool):
        s["muted"] = args["muted"]
    if args.get("mode") in MODES:
        s["mode"] = args["mode"]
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
    "queue": cmd_queue,
    "settings_get": cmd_settings_get,
    "settings_set": cmd_settings_set,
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
    threading.Thread(target=producer_loop, daemon=True).start()
    threading.Thread(target=player_loop, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # launchd stop -> clean exit
    print(f"listening on {SOCKET_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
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
