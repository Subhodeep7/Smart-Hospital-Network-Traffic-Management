# Hospital IoT Network Lab — Adaptive QoS

The default page now provides the [hospital operations presentation dashboard](docs/OPERATIONS_DASHBOARD.md), with real ICU event injection, matched replay, packet inspection and verified queue evidence. The original guided view remains at `/guided`.

For the minimal **Run Test → NetAnim → results table** ns-3 presentation page, run `powershell -ExecutionPolicy Bypass -File .\START_NS3_DEMO.ps1` and open http://127.0.0.1:8084/ns3.html. The live browser workflow, native automatic playback completion, unchanged trained model, and packet metrics were verified on 18 November 2026. See [run steps and evidence](ns3-integration/NETANIM_DEMO.md#minimal-presentation-page-18-november-update).

A working computer-networking laboratory that asks: **when ICU sensors, laboratory transfers and guest traffic share a congested link, how can we protect time-sensitive traffic?**

Software IoT devices send **real UDP packets** through Linux network namespaces and Open vSwitch. A Java controller measures the traffic, calls a trained congestion model, and changes **actual Linux HTB queues**. The browser starts experiments and shows measurements and policy decisions. Sensor values are synthetic; physical medical devices are not required.

## Start on this computer

Open PowerShell in `HospitalNetwork` and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\START_NETWORK_LAB.ps1
```

Open **http://127.0.0.1:8083/**. The badge must say **LINUX NETWORK LAB**. Select a mode and click **Run experiment**, or **Compare all 3 modes**. A 90-second comparison takes about five minutes, including startup and cleanup. Internet is not needed after installation. The launcher uses the installed Ubuntu-24.04 WSL distribution. Keep the computer awake during a run.

To stop the project services:

```powershell
powershell -ExecutionPolicy Bypass -File .\STOP_NETWORK_LAB.ps1
```

The persistent database is `data/hospital_lab.mv.db`; measurements and evidence are in `results/experiment_ID/`. Restarting the app retains saved trials. Do not run the old Windows demo backend at the same time: it occupies port 8080 and cannot apply Linux QoS.

For your presentation, read [the demo walkthrough](docs/PRESENTATION_GUIDE.md), [verification notes](docs/VERIFICATION.md), and the generated measured-results report in `results/COMPARISON.md`.

## What we built

```text
h1 10.0.0.1  ICU pulse sensor + 200 kbps UDP stream ─┐
h2 10.0.0.2  Lab temperature sensor + TCP transfer ─┼─ s1
h3 10.0.0.3  Room sensor + guest TCP transfer ──────┘   │
                                                     │ s1-eth4
                                           10 Mbps / 5 ms bottleneck
                                                     │
                                                     s2 ── h4 10.0.0.4
                                                     │     TCP servers :5201/:5202
                                                     └── IoT gateway 10.0.0.254
                                                           UDP :5010 sensors
                                                           UDP :5005 ICU collector
                                                                  │
                                                           HTTP → Java management :8081
                                                                  │
                                                        H2 database + dashboard

Control loop: one-second telemetry → 10-second features → predictor :5001
              → risk + hysteresis → Java policy engine → tc on s1-eth4
Local lab agent :5002 owns the topology, traffic processes and experiment lifecycle.
```

All hosts share `10.0.0.0/24`. Access links are 100 Mbps; host access adds 1 ms delay. The gateway is in the root Linux namespace and can reach backend localhost. The switches use bridge forwarding; an external OpenFlow controller is not required or claimed.

### End-to-end IoT implementation

Three independent device processes publish timestamped JSON datagrams once per second. `icu-01` publishes pulse values, `lab-01` refrigerator temperature, and `room-01` room temperature. Each packet includes device ID, sequence, value and send time.

The gateway validates the source-IP/device mapping, timestamps reception, and puts the reading in a bounded 100-item queue. A separate HTTP worker writes it to the Java API. This separates UDP reception from API latency. The database stores readings by experiment; the dashboard marks a device offline after ten seconds without a recent reading. The delay shown is sensor-send to gateway-receive time, excluding HTTP/database time. All namespaces share the host clock.

The high-rate ICU stream is a **separate measurement workload**, not a simulated ECG diagnosis. Its sequence numbers and timestamps supply delay, jitter and a sequence-gap loss estimate. The low-rate IoT readings demonstrate device integration and experience the same network classes.

## The QoS model

All modes retain the same **10 Mbps parent** and **5 ms bottleneck delay**. Baseline is a shaped, shared queue; it is not an unbounded link.

| Mode | ICU rate / ceiling | Lab rate / ceiling | Guest rate / ceiling |
|---|---:|---:|---:|
| Baseline (`NONE`) | One shared 10 Mbps class | Shared | Shared |
| Static (`STATIC`) | 2 / 4 Mbps | 4 / 8 Mbps | 1 / 10 Mbps |
| Adaptive relaxed | 2 / 4 Mbps | 4 / 8 Mbps | 1 / 10 Mbps |
| Adaptive protected | 2 / 6 Mbps | 4 / 8 Mbps | 0.5 / 4 Mbps |

**Rate** configures a class's reserved share when needed and schedulable under its parent. **Ceiling** limits how much spare capacity it may borrow. Ceilings do not increase physical capacity or add together into guaranteed bandwidth. Unused reservations are available for borrowing. ICU/lab/guest priorities are 0/1/2. Source-IP u32 filters select ICU (`10.0.0.1`) and lab (`10.0.0.2`); other traffic uses the guest class.

Each leaf has a netem FIFO queue limited to 100 packets, with 5 ms delay. Baseline has one such leaf; class-based modes have three. Thus the comparison changes both isolation and aggregate queue capacity. Do not describe it as an isolated evaluation of the ML algorithm alone. Adaptive transitions change HTB classes in place, retaining queues and fixed delay; topology initialization and between-trial cleanup rebuild the root queue.

### Prediction and stable control

1. Collect one complete telemetry record per second: root transmitted bytes, leaf backlog, ICU packet timing/gaps, and lab/guest ingress rates.
2. Wait for ten contiguous, fresh seconds. Compute 15 features: utilization mean/std/max; ICU mean-delay mean/std and mean window-p95; jitter mean/std; loss mean/max; lab/guest ingress means; backlog mean/max; window size.
3. A Random Forest estimates whether **any of the next five seconds** will have utilization above 85% or ICU gap-loss above 1%. This is a prediction target, not a guaranteed five-second warning.
4. Three consecutive fresh scores ≥0.70 install protection. Five consecutive scores <0.30 enter cooldown while retaining protection. After at least 30 seconds in cooldown, a low score permits relaxation. Renewed sustained high risk returns to the protected state.
5. Failed/unavailable ML calls select static QoS. A 500 ms inference timeout and a circuit breaker (three failures, 60-second pause) prevent repeated blocking. Failed tc commands are audited and are not reported as successful profile changes. Stale or incomplete telemetry does not drive new decisions.

The model is trained on complete separate experiments. Training/validation/test splits are by **experiment**, not randomly split overlapping windows. This avoids sharing adjacent windows from one trial between training and test. Model metadata records split IDs, precision, recall, F1, ROC AUC, confusion matrix and feature importance. Validation remains limited to this topology and workload family.

Static QoS may already protect a 200 kbps ICU stream well because its reservation is 2 Mbps. Adaptive QoS need not outperform static latency; its additional mechanism is changing spare-bandwidth allocation with predicted risk. Present the measured comparison honestly.

## Networking concepts: why they matter and alternatives

| Concept implemented | Why used / what makes the integration advanced | Alternative and trade-off |
|---|---|---|
| Linux namespaces, virtual Ethernet and Mininet | Separate real host stacks and run actual socket applications in a repeatable topology | Physical switches increase realism and cost; ns-3 offers discrete-event simulation |
| Ethernet, IPv4, ARP and Open vSwitch bridging | Supply a working network and a known contention point | Routed departmental subnets/VLANs improve isolation; not implemented here |
| TCP competing with UDP | Show congestion-controlled bulk traffic sharing capacity with timely datagrams | UDP background traffic fixes offered load but lacks TCP congestion response |
| HTB hierarchical scheduling | Combine departmental reservations, priorities, borrowing and caps | Strict priority risks starvation; FIFO lacks isolation; FQ-CoDel/CAKE offer different fairness/AQM goals |
| Source-IP traffic classification | Map departments to queues in a visible, explainable way | DSCP, VLAN priority and authenticated identities scale differently; IP identity is not authenticated |
| Netem delay and finite queues | Keep propagation delay fixed and expose backlog/drops | Hardware impairment appliances or richer wireless/WAN models require more setup |
| IoT edge gateway | Translate small UDP sensor messages to a persistent HTTP application | MQTT adds brokered publish/subscribe and delivery QoS; CoAP supplies constrained-device request/response |
| Bounded asynchronous buffering | Keep slow API calls from blocking UDP reception | Durable queues/retries support recovery but require deduplication and storage |
| Timestamp/sequence telemetry | Measure timeliness, jitter and loss estimates beyond a successful ping | Packet capture, SNMP or streaming telemetry give other observability trade-offs |
| Predictive feedback control | Connect measurement, ML, hysteresis and actual queue changes with audit evidence | Static QoS is simpler; utilization thresholds avoid ML; other time-series models need separate evaluation |
| Timeout, circuit breaker, safe fallback | Keep a failed prediction service from disabling fixed traffic protection | Manual intervention is simpler but slower; redundant controllers add complexity |

The project is advanced because these mechanisms work together across application, transport and packet scheduling layers. It does not invent a new transport protocol. **Network QoS here means bandwidth/queue treatment. MQTT QoS levels refer to message delivery semantics and are a different concept.**

## Reproduce experiments and train

The dashboard runs low load for 20% of a trial, overload for 45%, then recovery for 35%. TCP pacing targets are lab/guest 1/2 Mbps during low/recovery and 6/20 Mbps during overload. The ICU stream stays at 200 kbps. Separate server ports allow concurrent clients. TCP throughput is congestion-controlled; target rates are not guaranteed delivered rates.

```bash
# In HospitalNetwork, with the lab already running
python3 simulation/run_experiments.py --api http://192.0.2.254:8081 --mode NONE --trials 5 --duration 60 --seed 100
# Choose IDs of completed independent trials printed by the dashboard:
python3 ml-service/train.py --api http://192.0.2.254:8081 --experiments ID1 ID2 ID3 ID4 ID5
curl -X POST http://192.0.2.254:5001/reload
python3 simulation/run_experiments.py --api http://192.0.2.254:8081 --trials 3 --duration 90 --seed 42
```

Comparison mode shuffles mode order per trial and uses matching duration, traffic targets and sensor seed. The seed controls synthetic readings and mode ordering; it cannot make Linux scheduling or TCP identical between trials. Do not train on the later comparison trials when evaluating the frozen model.

Each result directory contains raw `metrics.csv/json`, `summary.json`, installed `tc_qdisc.json`, `tc_class.txt` (or JSON when supported), `tc_filter.json`, IoT snapshot, prediction records, policy events and process logs. Partial trials are explicitly marked incomplete and must be excluded from summary comparisons. Interrupted iperf clients at phase boundaries can log interruption messages; this is expected when the traffic target changes.

### Measurement definitions and limits

- **ICU delay:** sender-to-receiver wall-clock difference for the dedicated UDP stream; p95 is calculated within each received one-second window.
- **Jitter:** smoothed absolute transit-time difference, updated with weight 1/16.
- **Gap loss:** missing sequence positions relative to the highest sequence received; duplicates are ignored. Reordering/late packets can move gaps across windows. A fully missing tail cannot be inferred until later packets arrive.
- **Utilization:** root qdisc byte delta ×8 divided by elapsed monotonic time and 10 Mbps, capped at 100%. Root and child bytes are not double-counted.
- **Backlog:** sum of leaf queues, avoiding root/child duplication.
- **Lab/guest rate fields:** measured **ingress** bytes on s1's host-facing interfaces, not server goodput.
- **Summary percentiles:** percentiles of per-second p95 values, not a single exact percentile over every packet. Timing on WSL depends on CPU scheduling. Short runs are illustrative, not clinical guarantees or statistically conclusive superiority claims.

## Fresh Ubuntu installation

Ubuntu 24.04 with a kernel supporting namespaces, Open vSwitch, HTB and netem is required. On Windows use WSL2 with Ubuntu-24.04. In Ubuntu:

```bash
sudo bash simulation/setup_ubuntu.sh
sudo bash start_lab.sh
```

Setup installs Java 21, Maven, Mininet, Open vSwitch, iperf3 and Ubuntu's Python scientific packages, then builds/tests the backend. The `lab` profile uses embedded persistent H2, so MySQL is not required. The original MySQL profile is optional and is not the verified classroom launcher. Root is required for this local teaching lab's namespace/tc operations; web services bind to loopback.

## Tests and troubleshooting

```powershell
# Windows: UDP loopback tests
python -m unittest discover -s simulation -p "test_*.py"
```

```bash
# Ubuntu: ML windowing/split tests
python3 -m unittest discover -s ml-service -p 'test_*.py'
# Java 21+ and Maven
mvn -f backend/pom.xml test
```

- Agent offline: run the launcher and inspect `runtime/network.log` and `runtime/backend.log`.
- Port 8080 occupied: stop the older project demo process, then use the full lab launcher. Do not run two backends against the database.
- No trained model: train and reload; adaptive operation explicitly falls back to static and identifies the prediction source.
- Sensors offline after a saved trial: expected; sensors run only during experiments. Select Run to get live readings.
- Restart after a crash: the backend marks interrupted RUNNING experiments FAILED. Saved completed results remain available.
- WSL may report VirtioProxy fallback on this PC. Real Mininet traffic was tested; the JVM launcher forces IPv4. Windows UDP loopback tests are used because this WSL configuration does not reliably deliver localhost UDP.

## Source map

`simulation/network_lab.py` owns the real network and experiments; `iot_sensor.py` and `iot_gateway.py` implement IoT; `icu_sender.py`, `icu_receiver.py`, `monitor.py` measure traffic. `backend/.../qos` contains the policy state machine and tc actuator. `backend/.../prediction` builds features and handles inference failures. `ml-service/train.py` and `serve.py` train/serve the model. `backend/src/main/resources/templates/dashboard.html` and `static/js/lab.js` provide the local, CDN-free interface.

## Reproducing the included trained model

The included model `rf-0908c3ea88` uses trials 4–9 for training, 10 for validation and 11 for held-out test. Training includes baseline and static traffic; validation/test are separate static trials. The saved test F1 is 0.808 (precision 95.5%, recall 70.0%) over 47 windows. Validation F1 is lower, 0.622, so report the variation and small sample rather than presenting one score as universal accuracy. Run `python3 ml-service/train.py --api http://192.0.2.254:8081 --experiments 4 5 6 7 8 9 10 11` in the installed environment to reproduce this dataset split. The later comparison trials are not training data for this frozen model.

### Linux management transport on this PC

WSL's VirtioProxy localhost path produced intermittent TCP resets and failed UDP loopback probes. The launcher adds **192.0.2.254/32 to Linux lo** and binds the agent (:5002), predictor (:5001), and an additional backend connector (:8081) there. These are local management endpoints; no Windows network settings or public listener are added. Windows browser access uses the local stdio bridge on 127.0.0.1:8083. Sensor data still traverses the Mininet topology to 10.0.0.254; it does not bypass the bottleneck through this management path.

The default standalone Python script bindings remain 127.0.0.1; the integrated launcher supplies the management address. The launcher recreates the address after WSL restarts. Use the launcher rather than starting only the lab-profile JAR manually, because that profile requires the Linux loopback address to exist.



## Where the networking layers appear

| Layer / mechanism | Concrete implementation |
|---|---|
| Application | Synthetic sensor JSON, HTTP APIs, iperf3 and the prediction service |
| Transport | UDP datagrams for sensors/ICU measurements; TCP for bulk transfers and HTTP |
| Network | IPv4 addresses and source-IP classification; the test hosts share one subnet |
| Link | Virtual Ethernet interfaces and Open vSwitch bridge forwarding |
| Host egress scheduling | Linux HTB classes and netem leaf queues on s1-eth4 |

This topology demonstrates switching and scheduling, not inter-subnet routing. The static class rates sum to 7 Mbps and protected rates to 6.5 Mbps, both within the 10 Mbps parent. The remainder is available for borrowing. The ICU generator's 200 kbps target refers to its UDP payload; headers add some wire overhead. None of these bandwidth figures is an end-to-end deadline guarantee.

Before the talk, allow approximately two minutes for a cold WSL/Java startup. When the lab is idle, the reproducible delivery check is `sudo python3 simulation/verify_delivery.py` in Ubuntu from the project folder. It verifies service health, the model, all nine reference trials, their IoT and queue evidence, and report serving; its output is saved in `docs/delivery_check.json`.

## Final reference results (15 October 2026)

Nine complete 90-second trials (three per mode, matched seeds 42/43/44) measured median overload-window p95 delay of **174.74 ms without QoS**, **6.85 ms with static QoS**, and **6.91 ms with adaptive QoS**. This is the median across trial-level medians of one-second p95 values, not a global packet percentile. Static and adaptive both protect this low-rate ICU stream; the adaptive contribution is audited prediction-driven allocation changes, not a demonstrated latency advantage over static. See [the measured report](results/COMPARISON.md) for raw evidence and limitations.

The final preflight passed for all nine reference trials: all three IoT sources, successful QoS actions, the frozen model, and the dashboard report endpoints. See [delivery_check.json](docs/delivery_check.json).


## Windows browser connection

Use **http://127.0.0.1:8083/** on this computer. The Windows launcher starts a Python standard-library bridge listening only on Windows loopback. It carries HTTP requests through a persistent WSL stdin/stdout worker to the Linux-only management endpoint at 192.0.2.254:8081. This avoids the unreliable WSL VirtioProxy TCP forwarding observed on port 8080. No listener was widened to all interfaces. Windows Python 3 is required and is installed here. The stop launcher stops the owned bridge process as well as the Linux services.

On native Linux, use the Java listener at 127.0.0.1:8080. On this Windows/WSL machine use 8083, including CLI checks: `python simulation/verify_delivery.py --api http://127.0.0.1:8083`. The bridge is management transport only; sensor datagrams still cross the measured Mininet bottleneck.


## Guided dashboard

The interface now follows five steps: choose a mode, follow the current traffic phase, read explained measurements, inspect bandwidth decisions, and revisit saved trials. The live explanation uses actual agent phase and queue state. “Why this matters” provides a short explanation for the selected trial. Saved readings are explicitly labeled and stopped sensors are expected after completion. Detailed topology and model metadata are expandable. Reference comparison cards remain tied to the original nine verified trials.
