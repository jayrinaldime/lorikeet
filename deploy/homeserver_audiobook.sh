#!/usr/bin/env bash
# Offload EPUB & PDF audiobook conversion to the homeserver over SSH.
set -euo pipefail

HOST="${AUDIOMO_HOST:-homeserver}"
REMOTE_DIR="~/audiobook-converter"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

usage() {
    cat <<'EOF'
Usage: ./deploy/homeserver_audiobook.sh <command> [args...]

Commands:
  deploy                  Sync converter scripts to homeserver
  push [local_dir]        Upload books to homeserver inbox (default: ./to_convert)
  start [extra_args...]   Start background batch conversion on homeserver
                          (extra args passed to batch_convert.py, e.g. -v bm_george -s 1.1)
  status                  Check whether conversion is running and show recent log output
  logs [lines]            Show conversion log (default: 40 lines; pass -f to follow)
  stop                    Stop the running background batch conversion
  pull [local_dir]        Download finished audiobooks from homeserver (default: ./audiobooks)
  list                    List books in homeserver inbox and output folders
EOF
}

cmd="${1:-help}"
shift || true

case "$cmd" in
    deploy)
        ssh "$HOST" "mkdir -p $REMOTE_DIR/inbox/epub $REMOTE_DIR/inbox/pdf $REMOTE_DIR/output $REMOTE_DIR/logs"
        rsync -avz \
            "$REPO_DIR/src/kokoro_voice/models/pronunciations" \
            "$REPO_DIR/src/kokoro_voice/models/settings.py" \
            "$REPO_DIR/tools/audiobooks/companion_pdf.py" \
            "$REPO_DIR/tools/audiobooks/audiobook_base" \
            "$REPO_DIR/tools/audiobooks/epub2audio.py" \
            "$REPO_DIR/tools/audiobooks/pdf2audio.py" \
            "$REPO_DIR/tools/audiobooks/batch_convert.py" \
            "$HOST:$REMOTE_DIR/"
        ssh "$HOST" "chmod +x $REMOTE_DIR/epub2audio.py $REMOTE_DIR/pdf2audio.py $REMOTE_DIR/batch_convert.py"
        echo "Deployed converter scripts to $HOST:$REMOTE_DIR"
        ;;

    push)
        local_src="${1:-$REPO_DIR/to_convert}"
        if [[ ! -d "$local_src" ]]; then
            echo "Error: local directory not found: $local_src" >&2
            exit 1
        fi
        ssh "$HOST" "mkdir -p $REMOTE_DIR/inbox"
        rsync -avh --progress --exclude='.DS_Store' "$local_src/" "$HOST:$REMOTE_DIR/inbox/"
        echo "Uploaded books from $local_src to $HOST:$REMOTE_DIR/inbox/"
        ;;

    start)
        extra_args=""
        for arg in "$@"; do
            extra_args+=" $(printf '%q' "$arg")"
        done
        ssh "$HOST" "bash -lc '
            export PATH=\"\$HOME/.local/bin:\$PATH\"
            cd \$HOME/audiobook-converter
            if [[ -f logs/batch.pid ]] && kill -0 \$(cat logs/batch.pid) 2>/dev/null; then
                echo \"Batch conversion is already running (PID \$(cat logs/batch.pid)).\"
                exit 1
            fi
            nohup \$HOME/audiobook-converter/.venv/bin/python -u batch_convert.py inbox -o output $extra_args > logs/batch.log 2>&1 < /dev/null &
            echo \$! > logs/batch.pid
            echo \"Started batch conversion on homeserver (PID \$(cat logs/batch.pid)).\"
            echo \"Log: ~/audiobook-converter/logs/batch.log\"
        '"
        ;;

    status)
        ssh "$HOST" 'bash -lc "
            cd \$HOME/audiobook-converter
            if [[ -f logs/batch.pid ]] && kill -0 \$(cat logs/batch.pid) 2>/dev/null; then
                echo \"Status: RUNNING (PID \$(cat logs/batch.pid))\"
            else
                echo \"Status: IDLE\"
            fi
            echo \"--- Output MP3 count ---\"
            find output -name \"*.mp3\" 2>/dev/null | wc -l | xargs -I{} echo \"{} MP3 file(s) generated\"
            if [[ -f logs/batch.log ]]; then
                echo \"--- Last 15 log lines ---\"
                tail -n 15 logs/batch.log
            fi
        "'
        ;;

    logs)
        if [[ "${1:-}" == "-f" ]]; then
            ssh "$HOST" "tail -f $REMOTE_DIR/logs/batch.log"
        else
            lines="${1:-40}"
            ssh "$HOST" "tail -n $lines $REMOTE_DIR/logs/batch.log"
        fi
        ;;

    stop)
        ssh "$HOST" 'bash -lc "
            cd \$HOME/audiobook-converter
            if [[ -f logs/batch.pid ]] && kill -0 \$(cat logs/batch.pid) 2>/dev/null; then
                pid=\$(cat logs/batch.pid)
                pkill -P \$pid 2>/dev/null || true
                kill \$pid 2>/dev/null || true
                rm -f logs/batch.pid
                echo \"Stopped batch conversion (PID \$pid).\"
            else
                echo \"No batch conversion is currently running.\"
            fi
        "'
        ;;

    pull)
        local_dst="${1:-$REPO_DIR/audiobooks}"
        mkdir -p "$local_dst"
        rsync -avh --progress "$HOST:$REMOTE_DIR/output/" "$local_dst/"
        echo "Downloaded audiobooks to $local_dst"
        ;;

    list)
        ssh "$HOST" 'bash -lc "
            cd \$HOME/audiobook-converter
            echo \"=== Inbox ===\"
            find inbox -type f \( -iname \"*.epub\" -o -iname \"*.pdf\" \) | sort
            echo
            echo \"=== Output ===\"
            ls -lh output 2>/dev/null || true
        "'
        ;;

    *)
        usage
        ;;
esac
