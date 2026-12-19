#!/usr/bin/env python3
"""Continuously pull completed MP3s from a Colab session to ./audiobooks/ and stop Colab when done."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

COLAB_BIN = os.path.expanduser("~/.local/bin/colab")


def colab_exec_json(session: str, code: str) -> dict:
    res = subprocess.run(
        [COLAB_BIN, "exec", "-s", session],
        input=code,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if res.returncode != 0:
        raise RuntimeError(f"colab exec failed ({res.returncode}): {res.stderr.strip()}")
    # Find the last JSON line in stdout
    for line in reversed(res.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            return json.loads(line)
    raise RuntimeError(f"No JSON payload in colab exec output: {res.stdout!r}")


def query_remote_state(session: str, remote_root: str) -> dict:
    code = f"""
import json, os
from pathlib import Path

root = Path({remote_root!r})
out_dir = root / "output"
pid_file = root / "logs" / "batch.pid"

running = False
if pid_file.exists():
    try:
        pid = int(pid_file.read_text().strip())
        os.kill(pid, 0)
        running = True
    except Exception:
        running = False

mp3s = []
if out_dir.exists():
    for p in sorted(out_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in {".mp3", ".pdf"} or p.name.endswith(".tmp.mp3") or p.name.endswith(".tmp"):
            continue
        try:
            st = p.stat()
            if st.st_size > 0:
                mp3s.append({{"rel": str(p.relative_to(out_dir)), "size": st.st_size}})
        except FileNotFoundError:
            pass

remaining = 0
inbox = root / "inbox"
if inbox.exists():
    remaining = sum(
        1 for p in inbox.rglob("*")
        if p.is_file() and p.suffix.lower() in {{".epub", ".pdf"}} and not p.name.startswith(".")
    )

print(json.dumps({{"running": running, "remaining_inbox": remaining, "mp3s": mp3s}}))
"""
    return colab_exec_json(session, code)


def download_file(session: str, remote_path: str, local_path: Path) -> None:
    local_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = local_path.with_name(f".{local_path.name}.tmp")
    res = subprocess.run(
        [COLAB_BIN, "download", "-s", session, remote_path, str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if res.returncode != 0:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"colab download failed for {remote_path}: {res.stderr.strip()}")
    tmp_path.replace(local_path)


def main() -> int:
    p = argparse.ArgumentParser(description="Sync finished audiobook MP3s from Colab to local disk.")
    p.add_argument("-s", "--session", default="audiobook", help="Colab session name (default: audiobook)")
    p.add_argument("-o", "--output", type=Path, default=Path("audiobooks"), help="Local output folder")
    p.add_argument("--remote-root", default="/content/audiobook", help="Remote workdir on Colab")
    p.add_argument("--interval", type=int, default=30, help="Poll interval in seconds (default: 30)")
    p.add_argument("--stop-when-done", action="store_true", help="Stop the Colab runtime after all MP3s are synced")
    p.add_argument("--once", action="store_true", help="Sync once and exit")
    args = p.parse_args()

    local_root = args.output.expanduser().resolve()
    local_root.mkdir(parents=True, exist_ok=True)

    print(f"Syncing session '{args.session}' -> {local_root} (stop_when_done={args.stop_when_done})", flush=True)

    while True:
        try:
            state = query_remote_state(args.session, args.remote_root)
            mp3s = state["mp3s"]
            running = state["running"]
            remaining = state["remaining_inbox"]

            downloaded = 0
            for item in mp3s:
                rel = item["rel"]
                remote_size = item["size"]
                local_file = local_root / rel
                if local_file.exists() and local_file.stat().st_size == remote_size:
                    continue
                remote_path = f"{args.remote_root}/output/{rel}"
                download_file(args.session, remote_path, local_file)
                downloaded += 1
                print(
                    f"[downloaded] {rel} ({remote_size / (1024*1024):.1f} MB)",
                    flush=True,
                )

            if downloaded > 0 or not running:
                print(
                    f"[status] running={running}, remaining_books={remaining}, "
                    f"remote_mp3s={len(mp3s)}, newly_downloaded={downloaded}",
                    flush=True,
                )

            if args.once:
                return 0

            if not running:
                # One final check to ensure nothing was written right as the process exited
                final_state = query_remote_state(args.session, args.remote_root)
                for item in final_state["mp3s"]:
                    rel = item["rel"]
                    local_file = local_root / rel
                    if not (local_file.exists() and local_file.stat().st_size == item["size"]):
                        download_file(args.session, f"{args.remote_root}/output/{rel}", local_file)
                        print(f"[downloaded] {rel}", flush=True)

                print(f"All done! Synced {len(final_state['mp3s'])} MP3 file(s) to {local_root}", flush=True)
                if args.stop_when_done:
                    print(f"Stopping Colab session '{args.session}'...", flush=True)
                    subprocess.run([COLAB_BIN, "stop", "-s", args.session], check=False)
                return 0

        except Exception as e:
            print(f"[warn] Sync error (will retry in {args.interval}s): {e}", file=sys.stderr, flush=True)
            if args.once:
                return 1

        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
