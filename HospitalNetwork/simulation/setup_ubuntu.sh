#!/usr/bin/env bash
# Ubuntu 24.04 / WSL2 setup. The lab profile uses an embedded persistent database.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [ "$(id -u)" -ne 0 ]; then echo "Run: sudo bash simulation/setup_ubuntu.sh"; exit 1; fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y openjdk-21-jdk maven mininet openvswitch-switch iperf3 iproute2 curl tcpdump python3-numpy python3-sklearn python3-joblib python3-matplotlib
service openvswitch-switch start
mvn -f backend/pom.xml package
mkdir -p docs runtime results data
{ date -u; uname -a; java --version; python3 --version; mn --version; ovs-vsctl --version; tc -Version; iperf3 --version; } > docs/versions.txt
printf 'Setup complete. Run: sudo bash start_lab.sh\n'
