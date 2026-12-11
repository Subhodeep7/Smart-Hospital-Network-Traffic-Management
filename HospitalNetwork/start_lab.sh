#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
ROOT="$PWD"
if [ "$(id -u)" -ne 0 ]; then echo "Run with sudo (Mininet and tc require network privileges)."; exit 1; fi
mkdir -p runtime results data
JAR="$ROOT/backend/target/hospital-qos-1.0.0-SNAPSHOT.jar"
test -f "$JAR" || { echo "Build first: mvn -f backend/pom.xml package"; exit 1; }
service openvswitch-switch start
# Keep internal calls inside Linux instead of WSL VirtioProxy's localhost path.
ip address replace 192.0.2.254/32 dev lo
start_process() {
    local name="$1"; shift
    if [ -f "runtime/$name.pid" ]; then
        local pid command_line
        pid="$(cat "runtime/$name.pid")"
        if [[ "$pid" =~ ^[0-9]+$ ]] && [ -r "/proc/$pid/cmdline" ]; then
            command_line="$(tr '\0' ' ' < "/proc/$pid/cmdline")"
            case "$name:$command_line" in
                rescue:*"$ROOT/ns3-integration/rescue_agent.py"*|network:*"$ROOT/simulation/network_lab.py"*|ml:*"$ROOT/ml-service/serve.py"*|backend:*"$JAR"*)
                    echo "$name already running"; return ;;
            esac
        fi
    fi
    nohup "$@" > "runtime/$name.log" 2>&1 < /dev/null &
    echo $! > "runtime/$name.pid"
}
start_process backend java -Djava.net.preferIPv4Stack=true -jar "$JAR" --spring.profiles.active=lab
for attempt in $(seq 1 60); do
    if curl --max-time 3 -fsS http://192.0.2.254:8081/api/health > /dev/null 2>&1; then break; fi
    sleep 2
done
curl --max-time 3 -fsS http://192.0.2.254:8081/api/health || { tail -50 runtime/backend.log; exit 1; }
start_process ml python3 -u "$ROOT/ml-service/serve.py" --bind 192.0.2.254
if [ -x "$ROOT/runtime/rescue-build/live-rescue" ]; then
    start_process rescue python3 -u "$ROOT/ns3-integration/rescue_agent.py"
fi
start_process network python3 -u "$ROOT/simulation/network_lab.py" --bind 192.0.2.254 --api http://192.0.2.254:8081
for attempt in $(seq 1 30); do
    if curl --max-time 3 -fsS http://192.0.2.254:5002/status 2>/dev/null; then
        echo; echo "READY: http://127.0.0.1:8080 — choose a mode and Run network experiment."; exit 0
    fi
    sleep 1
done
tail -50 runtime/network.log
exit 1
