#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
curl --max-time 3 -s -X POST http://192.0.2.254:5002/stop > /dev/null || true
for name in rescue network ml backend; do
    file="runtime/$name.pid"
    test -f "$file" || continue
    process_id="$(cat "$file")"
    if [[ "$process_id" =~ ^[0-9]+$ ]] && [ -r "/proc/$process_id/cmdline" ]; then
        command_line="$(tr '\0' ' ' < "/proc/$process_id/cmdline")"
        case "$name:$command_line" in
            rescue:*rescue_agent.py*|network:*network_lab.py*|ml:*ml-service/serve.py*|backend:*hospital-qos-1.0.0-SNAPSHOT.jar*)
                kill "$process_id"
                for attempt in $(seq 1 25); do
                    kill -0 "$process_id" 2>/dev/null || break
                    sleep 1
                done ;;
            *) echo "PID mismatch for $name; leaving process untouched" ;;
        esac
    fi
done
echo "Project services stopped."
