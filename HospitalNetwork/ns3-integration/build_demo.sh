#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NS3_DIR="${NS3_DIR:-/home/mitra/ns-3-dev/ns-3.46.1}"
test -f "$NS3_DIR/build/lib/libns3.46.1-netanim-default.so"
cp "$PROJECT_DIR/src/hospital-qos-sim.cc" "$PROJECT_DIR/src/instrumentation.h" "$NS3_DIR/scratch/"
mkdir -p "$PROJECT_DIR/tools"
# The installed libraries are already built. Compile only this scenario to avoid
# rebuilding every optional wireless module during a presentation setup.
g++ -std=c++23 -O1 -I"$NS3_DIR/build/include" "$PROJECT_DIR/src/hospital-qos-sim.cc" \
  -L"$NS3_DIR/build/lib" -Wl,-rpath,"$NS3_DIR/build/lib" \
  -lns3.46.1-netanim-default -lns3.46.1-flow-monitor-default \
  -lns3.46.1-applications-default -lns3.46.1-internet-default \
  -lns3.46.1-point-to-point-default -lns3.46.1-traffic-control-default \
  -lns3.46.1-mobility-default -lns3.46.1-network-default -lns3.46.1-core-default \
  -o "$PROJECT_DIR/tools/hospital-qos-sim"
echo "Built $PROJECT_DIR/tools/hospital-qos-sim"
