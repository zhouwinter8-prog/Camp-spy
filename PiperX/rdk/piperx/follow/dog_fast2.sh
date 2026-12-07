#!/bin/bash
set -euo pipefail
cd "$HOME/piperx/follow"
export PYTHONPATH="$HOME/piperx/pylibs2:$HOME/piperx/orbbec_lib"
log_dir="$HOME/piperx/logs"
mkdir -p "$log_dir"
pid_file="$log_dir/run_dog.pid"

running_pid() {
    local pid
    pid=$(cat "$pid_file" 2>/dev/null) || return 1
    [[ "$pid" =~ ^[0-9]+$ && -r "/proc/$pid/cmdline" ]] || return 1
    grep -Fxzq "$PWD/run_dog.py" "/proc/$pid/cmdline" || return 1
    printf '%s\n' "$pid"
}

first=""
if (( $# )); then first=$1; fi
if [[ "$first" == --stop ]]; then
    if pid=$(running_pid); then
        kill -TERM "$pid"
        for attempt in {1..40}; do
            if ! running_pid >/dev/null; then
                echo "Follow process stopped."
                exit 0
            fi
            sleep 0.2
        done
        echo "Follow process is still shutting down. Inspect $log_dir/latest-follow.log."
        exit 1
    fi
    echo "No follow process started by this launcher."
    exit 0
fi

if [[ "$first" == --check-arm || "$first" == --help ]]; then
    exec python3 -u "$PWD/run_dog.py" "$@"
fi
if [[ "$first" == --recover ]]; then
    shift
    exec python3 -u "$PWD/arm_recover.py" --apply "$@"
fi
if [[ "$first" == --recover-check ]]; then
    shift
    exec python3 -u "$PWD/arm_recover.py" "$@"
fi
if pid=$(running_pid); then
    echo "Follow is already running (PID $pid). Use --stop before switching modes."
    exit 1
fi
if [[ "$first" == --live ]]; then
    set -- --speed 100 --max-deg-tick 6.0 --input-rate 999 "$@"
fi

log=$(mktemp "$log_dir/follow.XXXXXX.log")
ln -sfn "$log" "$log_dir/latest-follow.log"
setsid nohup python3 -u "$PWD/run_dog.py" "$@" > "$log" 2>&1 < /dev/null &
pid=$!
printf '%s\n' "$pid" > "$pid_file"
sleep 1
if ! running_pid >/dev/null; then
    cat "$log"
    exit 1
fi
echo "PID $pid | $log"
tail -n 6 "$log"
