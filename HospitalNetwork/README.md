# Code Blue: Hospital IoT Network and Adaptive QoS Lab

A connected teaching project showing how congestion can delay accurate hospital sensor readings, and how traffic prioritization can restore timely delivery. The dashboard connects a simulated ESP32/DHT22 sensor to a real ns-3 execution, displays receiver evidence, and opens the completed network trace in NetAnim. A separate Mininet dashboard preserves the original Linux networking experiments and controlled QoS comparisons.

**SIMULATION:** all device values are synthetic or acquired from a simulated device. This is a networking laboratory, not a clinical monitoring system. QoS repairs delivery under congestion; it does not repair a broken sensor or change its readings.

## Contents

- [Quick start](#quick-start)
- [Pages and architecture](#pages-and-architecture)
- [What happens when you click Run](#what-happens-when-you-click-run)
- [QoS policies and fair comparisons](#qos-policies-and-fair-comparisons)
- [Random Forest model](#random-forest-model)
- [Measurement formulas](#measurement-formulas)
- [NetAnim replay](#netanim-replay)
- [Live, simulated and offline data](#live-simulated-and-offline-data)
- [Installation and builds](#installation-and-builds)
- [Services and APIs](#services-and-apis)
- [Code and saved evidence](#code-and-saved-evidence)
- [Verification and tests](#verification-and-tests)
- [Troubleshooting](#troubleshooting)
- [Presentation walkthrough](#presentation-walkthrough)

## Quick start

On the configured Windows computer, open PowerShell in `HospitalNetwork`:

```powershell
powershell -ExecutionPolicy Bypass -File .\START_NETWORK_LAB.ps1
```

Alternatively, double-click [START_NETWORK_LAB.cmd](START_NETWORK_LAB.cmd). Open **http://127.0.0.1:8083/**. Keep the computer awake and the sensor page open during a run.

1. Leave the embedded Wokwi sensor selected for the default connected demonstration.
2. Click **Run**. The app boots the circuit, waits for its heartbeat, starts ns-3, and starts acquisition.
3. Watch sensor readings become late as competing traffic congests the link.
4. Click **Apply adaptive QoS**. Inspect the model decision, verified queue configuration, and subsequent receiver readings.
5. At completion, inspect the before/after measurements and native NetAnim recorded replay. Automatic replay is enabled by default; the manual replay button can reopen it.

To stop project services:

```powershell
powershell -ExecutionPolicy Bypass -File .\STOP_NETWORK_LAB.ps1
```

Close NetAnim separately when finished. First-time installation is covered below; the launcher assumes the required WSL tools and binaries are installed.

## Pages and architecture

| Page | Purpose |
| --- | --- |
| `/` | Connected Wokwi/ns-3 sensor rescue demonstration |
| `/explain.html` | Model code, thresholds, formulas and measurement limitations |
| `/sensor-setup.html` | Configured Wokwi firmware and sensor setup |
| `/operations` | Original Mininet operations dashboard, ICU events and three-mode comparison |
| `/guided` | Preserved original guided interface |

### Connected sensor demonstration

```mermaid
flowchart LR
    S[Wokwi ESP32 and DHT22] -->|Default: serial events| B[Browser]
    B --> J[Java API]
    S -->|Optional: public MQTT| M[MQTT broker]
    M --> P[Python bridge]
    J --> P
    P --> I[ns-3 ICU UDP sender]
    I --> Q[Queue and 10 Mbps bottleneck]
    L[Lab and guest traffic] --> Q
    Q --> R[ns-3 receiver]
    R -->|Receipt evidence and acknowledgement| P
    P --> J
    J --> B
    Q --> F[Measured feature windows]
    F --> RF[Random Forest and policy state machine]
    RF -->|Verified queue change| Q
    Q --> X[Completed XML trace]
    X --> N[Native NetAnim replay]
```

The default serial transport does not need a private IoT gateway or a separate Wokwi project tab. Public MQTT remains an explicit alternative. A local synthetic generator is a third, separately labelled source; it is never silently substituted for Wokwi.

Wokwi's embedded circuit uses its [experimental embedding example](https://github.com/wokwi/wokwi-embed-example), not a guaranteed stable production SDK. Internet access is needed to load it. The DHT22 represents environmental temperature and humidity, not patient vital signs.

### Preserved Mininet laboratory

```text
h1: ICU -------+
h2: Laboratory +-- s1 -- [s1-eth4: 10 Mbps, 5 ms] -- s2 -- h4 / receiver
h3: Guest -----+
```

Mininet runs Linux hosts/namespaces, Open vSwitch, real UDP/TCP traffic and Linux traffic-control queues. The receiver gateway is `10.0.0.254`; the management connection is separate. The high-rate ICU probe uses UDP 5005, ordinary IoT telemetry uses 5010, and manually triggered ICU events use 5011.

**These are two network experiment paths.** Wokwi readings enter the additive ns-3 scenario; they do not then traverse Mininet. The original topology, traffic scripts, trained model and HTB policies remain available through `/operations`.

## What happens when you click Run

1. The browser boots the embedded hospital circuit and waits for an instance-specific heartbeat. Startup is bounded at 90 seconds; the MQTT path includes a reconnect attempt after 35 seconds. A missing circuit prevents the connected run from starting.
2. The bridge starts the ns-3 process and authorizes sensor acquisition. Source instance, run identity and sequence checks prevent stale readings from another run being accepted as current data.
3. Each accepted reading is injected as an ICU UDP packet into ns-3. Receiver evidence records its identity and payload. A send acknowledgement alone is not proof of delivery.
4. The receiver acknowledgement returns to the sensor through the selected serial or MQTT channel. Source and receiver payloads can be compared to show that the reading stayed accurate.
5. Competing traffic increases at approximately 12.5 seconds of simulation time and remains active. The scenario uses a fixed 10 Mbps bottleneck and 5 ms link delay; the high-rate ICU measurement probe is separate from sparse sensor readings.
6. The dashboard treats a sensor packet with more than **50 ms one-way simulated network delay** as late. This is a teaching deadline, not a medical standard. An overdue receipt is not automatically a measured packet loss.
7. **Apply adaptive QoS** enables the class scheduler and model-controlled policy. Native queue readback establishes what actually changed. Subsequent receipts determine whether delivery recovered.
8. Natural completion pauses the embedded sensor, saves evidence and optionally opens NetAnim. Stop also terminates acquisition and the network run.

The UI offers 60, 120 and 180-second runs; the API accepts the supported 30-180-second range. Startup, trace collection and replay loading add wall-clock time. Simulation time and wall-clock time are distinct; lag is displayed rather than hidden.

## QoS policies and fair comparisons

### ns-3 rescue experiment

Before protection, traffic shares a FIFO queue. Enabling protection introduces class separation using the existing weighted DRR scheduler. Its relaxed weights are **1:1:1**; the protected profile is **7:2:1** for ICU, laboratory and guest traffic.

These are scheduler weights, **not Mbps reservations**. Class isolation can improve ICU delivery even when the model chooses HOLD at 1:1:1. A successful rescue therefore does not, by itself, prove that ML outperformed static QoS.

### Mininet policies

Only the allowlisted experiment modes `NONE`, `STATIC` and `ADAPTIVE` are accepted.

| Mode/profile | ICU rate / ceiling | Laboratory rate / ceiling | Guest rate / ceiling |
| --- | --- | --- | --- |
| NONE | Shared 10 Mbps queue | Shared queue | Shared queue |
| STATIC / adaptive relaxed | 2 / 4 Mbps | 4 / 8 Mbps | 1 / 10 Mbps |
| Adaptive protected | 2 / 6 Mbps | 4 / 8 Mbps | 0.5 / 4 Mbps |

The class-based HTB profiles preserve the ICU 2 Mbps minimum. A bandwidth reservation is not a universal latency guarantee. The ns-3 DRR scenario does not claim to implement this HTB reservation.

**Replay all three modes** on `/operations` uses the same seed, requested duration, bottleneck, traffic profile and scheduled ICU events at 10%, 45% and 80% of each trial. Mode order is shuffled; manual ICU injections are rejected during a comparison. Actual event timestamps remain available because operating-system scheduling is not perfectly deterministic.

Queue structure also differs: the baseline has one queue while class-based modes have multiple queue leaves. Interpret improvements as the combined policy change, including isolation and buffering, rather than attributing everything to the predictor. Interactive ns-3 before/after rescue is not a matched three-mode causal comparison.

## Random Forest model

The authoritative implementation is [train.py](ml-service/train.py); saved model information is in [metadata.json](ml-service/models/metadata.json). The ns-3 adapter imports the original extractor and verifies its feature contract instead of implementing a different model.

The training configuration is:

```python
RandomForestClassifier(
    n_estimators=100,
    max_depth=8,
    min_samples_leaf=3,
    class_weight='balanced',
    random_state=seed,
    n_jobs=2,
)
```

The model receives **10 contiguous one-second measurement windows** and estimates congestion risk over the **next five seconds**. A positive training label means that any second in that future interval has link utilization above 0.85 or ICU sequence-gap loss above 0.01.

| Feature group | Inputs |
| --- | --- |
| Link utilization | Mean, population standard deviation, maximum |
| ICU delay | Mean and standard deviation of per-second mean delay; mean of per-second p95 delay |
| ICU jitter | Mean and standard deviation |
| ICU loss | Mean and maximum |
| Competing traffic | Mean laboratory ingress and mean guest ingress |
| Queue backlog | Mean and maximum |
| Window | Window size |

These are 15 ordered inputs. Delay features come from the high-rate ICU probe, not from pretending that sparse Wokwi readings are a complete probe stream. The trained extractor's missing-value aggregation rules do not turn unavailable UI measurements into measured zeroes.

### Decision and fallback behavior

- Risk **at least 0.70 for three consecutive predictions** requests protection.
- Risk **below 0.30 for five consecutive predictions**, subject to the **30-second cooldown**, permits relaxation.
- Predictions require a complete feature window; the dashboard should show warmup before that.
- The existing service timeout and circuit breaker preserve fallback behavior: 500 ms timeout, three failures, and a 60-second breaker interval.
- Model unavailability invokes the configured static fallback; it is not reported as a successful live prediction.
- A policy request is not a verified network change. Inspect native scheduler/`tc` evidence and the policy audit trail.

See [ml_adapter.py](ns3-integration/ml_adapter.py) and [PolicyService.java](backend/src/main/java/com/hospitalnet/qos/PolicyService.java) for the exact state machines and actuator mapping.

The saved metadata separates training experiments 4-9, validation experiment 10 and test experiment 11. Test precision is approximately 0.955, recall 0.700 and F1 0.808 over 47 windows; validation F1 is approximately 0.622. These are limited held-out training-dataset results, not a claim of that accuracy on every ns-3 run or on real hospitals.

## Measurement formulas

Measurements must retain their clock, scope and units. The ns-3 sender and receiver use simulation time. Mininet's timestamped ICU packets use the shared host clock. Neither is an Internet-wide clock-synchronization experiment.

Let `d_i` be an accepted packet's one-way delay, `n` the received sample count, `R` unique received packets in a window, and `dt` its duration in seconds.

| Metric | Calculation and interpretation |
| --- | --- |
| One-way delay | `receiver_timestamp - sender_timestamp`; converted to milliseconds |
| Mean delay | `sum(d_i) / n` |
| p50 / p95 | Sort delays and select nearest rank `ceil(q*n)`, with `q=0.50` or `0.95` |
| Transit jitter | Update `J = J + (abs(d_i - d_previous) - J) / 16`; window telemetry averages recorded jitter values |
| Population standard deviation | `sqrt(mean((x - mean(x))^2))` |
| Sequence-gap loss estimate | `E = max(R, highest_sequence - previous_highest)`; `loss = max(0, 1 - R/E)` when `E > 0` |
| Received payload throughput | `8 * received_payload_bytes / dt / 1e6` Mbps |
| Bottleneck utilization | Root transmitted byte delta converted to bits/s and divided by 10 Mbps; reported utilization is capped at 1 |
| Backlog | Actual sampled queue bytes/packets, not inferred from delay |
| Late sensor receipt | Measured one-way ns-3 delay exceeds 50 ms |
| Queue waiting time | Unavailable: no separate per-packet queue-residence measurement |

Sequence-gap loss is an estimate: reordering and late packets crossing window boundaries affect it. A missing receipt or UI timeout must not be relabelled as a measured drop. No-receipt windows have unavailable delay statistics, not zero delay.

Other important distinctions:

- **One-way delay is not RTT.** The acknowledgement path is not included in the displayed network delay.
- Wokwi acquisition, browser forwarding, public MQTT transport and bridge waiting are outside the ns-3 sender-to-receiver interval. A 10 ms result does not mean the entire cloud path took 10 ms.
- Whole-run p95 is computed from packet samples. An average of window p95 values is a different statistic, used by the trained feature extractor.
- Received payload throughput is not ingress load or Ethernet wire throughput. ns-3 utilization instrumentation accounts for its link-byte representation; preserve the displayed metric labels.
- The rescue after-period excludes the initial two-second policy transition. Stateful jitter can retain earlier history.
- Packet inspection shows sequence, class, sender timestamp, receiver timestamp and measured transit delay. Schematic 1x packet animation follows recorded transit; it does not claim to observe intermediate hop times. Very short transits can be shorter than a display frame.

Sources: [ICU receiver](simulation/icu_receiver.py), [ns-3 instrumentation](ns3-integration/instrumentation.h), [rescue scenario](ns3-integration/rescue_live.h).

## NetAnim replay

NetAnim is the native visualizer for the **completed recorded ns-3 trace**. It is not the process that generates live sensor readings, and it does not start at the beginning of acquisition.

When automatic replay is selected, the worker waits for ns-3 to finish and save its XML, then launches NetAnim with that exact run and autoplay. The UI distinguishes ready, loading, opened, finished and failed states. Large traces can take time to parse.

Successful opening requires an acknowledgement from the native process matching both its PID and canonical trace path. Each launch uses a unique acknowledgement so the same recording can be reopened. The launcher only replaces replay windows it owns; manually opened windows are left alone.

Replay speed is a viewing control, not a change to recorded timestamps or measured delay. The native CLI/acknowledgement integration requires the project's patched NetAnim build. See [NetAnim setup and demo](ns3-integration/NETANIM_DEMO.md), [launcher code](ns3-integration/netanim_launcher.py) and [patch installer](ns3-integration/install_netanim_cli.py).

## Live, simulated and offline data

| Component | What it actually represents |
| --- | --- |
| Embedded Wokwi source | Simulated ESP32/DHT22 acquisition with connected serial transport |
| Public MQTT source | Simulated sensor readings relayed through a real public broker |
| Local generator | Explicit synthetic input source; not Wokwi hardware emulation |
| ns-3 | Executing network simulation with recorded packet/queue events |
| Mininet | Real Linux networking in an emulated topology |
| Random Forest | Existing trained model when available; visible fallback otherwise |
| Charts and packet inspector | Backend receiver/counter measurements, with unavailable values preserved |
| NetAnim | Recorded network replay, not live acquisition |
| Offline/demo display | Labelled disconnected state or fixture; not a new measured experiment |

Only synthetic data belongs on public MQTT. A random topic reduces accidental collisions but is not authentication. QoS inside ns-3 cannot repair a failed Wokwi gateway, lost Internet access or upstream broker delivery.

## Installation and builds

The existing stack is preserved: Java 21, Maven, Spring Boot 3.2.5, Thymeleaf and browser HTML/CSS/JavaScript; Python measurement/model services; Ubuntu WSL with Mininet/Open vSwitch; and the additive C++ ns-3/Qt NetAnim integration. The lab profile uses H2; the original MySQL configuration remains available separately.

On the configured machine, the launcher targets **Ubuntu-24.04**. The existing ns-3 installation is under `/home/mitra/ns-3-dev/ns-3.46.1`; NetAnim is under `/mnt/c/Users/mitra/downloads/NS3/netanim/build/netanim`. These are machine-specific installation paths, not portable defaults.

For the original Linux lab dependencies, inspect and run [setup_ubuntu.sh](simulation/setup_ubuntu.sh) inside Ubuntu:

```bash
cd /mnt/c/Users/mitra/Documents/Documents/ComputerNetworks_CaseStudy/HospitalNetwork
bash simulation/setup_ubuntu.sh
```

That installer prepares the Mininet/backend/ML laboratory; it does **not** install the complete ns-3 and NetAnim toolchain. The latter needs ns-3 3.46.1, its build dependencies, a C++23-capable compiler, Qt and a working graphical WSLg session. MQTT additionally needs the project's Paho 2.x dependency. Consult the linked integration guide before changing machine paths.

Build the Java application and additive ns-3 scenario from `HospitalNetwork` in the configured Ubuntu environment:

```bash
mvn -f backend/pom.xml package
python3 ns3-integration/build_rescue.py
```

Stop running services before replacing application binaries, then restart with the Windows launcher. Java template/static-file edits need to reach the rebuilt running application. Python services also need restarting after code changes.

The runtime MQTT configuration is generated under `runtime/rescue-mqtt.json`; the optional public route uses the configured broker, currently HiveMQ on port 1883. Keep runtime files and experiment outputs separate from source changes.

## Services and APIs

| Endpoint/port | Role |
| --- | --- |
| Windows `127.0.0.1:8083` | Browser entry point and Windows-to-WSL bridge |
| Java 8080; Linux alias 8081 | Backend application and launcher routing |
| 5001 | ML service |
| 5002 | Mininet experiment agent |
| 5004 | ns-3 sensor rescue agent |

Use the browser-facing Java APIs rather than bypassing source startup and run lifecycle checks.

| Method and route | Purpose |
| --- | --- |
| `GET /api/health` | Application health |
| `GET /api/rescue/status` | Connected source, run, measurements, policy and replay state |
| `POST /api/rescue/run` | Start the configured rescue run |
| `POST /api/rescue/sensor-event` | Forward validated embedded sensor events |
| `POST /api/rescue/enable` | Enable adaptive rescue policy |
| `POST /api/rescue/stop` | Stop rescue acquisition/run |
| `POST /api/rescue/netanim` | Open completed native replay |
| `GET /api/lab/status` | Mininet agent state |
| `GET /api/lab/results` | Saved experiment results |
| `GET /api/lab/model` | Model information |
| `GET /api/lab/evidence/{id}` | Packet and queue evidence |
| `POST /api/lab/run` | Run an allowlisted QoS mode |
| `POST /api/lab/compare` | Matched three-mode replay |
| `POST /api/lab/event` | Uniquely sequenced ICU event from Mininet h1 |
| `POST /api/lab/stop` | Stop the active Mininet experiment |

Sensor-source choices and QoS-mode choices are different fields. Use the setup page and UI for the connected run: issuing a bare run request does not boot the browser's Wokwi circuit.

## Code and saved evidence

| Location | Responsibility |
| --- | --- |
| [backend](backend) | Java controllers, policy service, persistence, templates and static UI |
| [simulation/topology.py](simulation/topology.py) | Original Mininet topology |
| [simulation/network_lab.py](simulation/network_lab.py) | Mininet execution and comparison lifecycle |
| [simulation/icu_event.py](simulation/icu_event.py) | Sequenced manual ICU UDP injection |
| [simulation/icu_receiver.py](simulation/icu_receiver.py) | Probe timing, jitter and sequence accounting |
| [simulation/policy_evidence.py](simulation/policy_evidence.py) | Network policy evidence |
| [ml-service/train.py](ml-service/train.py) | Feature formulas, labels, training and evaluation |
| [ml-service/serve.py](ml-service/serve.py) | Prediction service |
| [ns3-integration/rescue_agent.py](ns3-integration/rescue_agent.py) | Sensor bridge, ns-3 lifecycle, receipts and replay orchestration |
| [ns3-integration/rescue_live.h](ns3-integration/rescue_live.h) | Connected ns-3 traffic and receiver scenario |
| [ns3-integration/ml_adapter.py](ns3-integration/ml_adapter.py) | Original model feature contract and policy mapping |
| [ns3-integration/netanim_launcher.py](ns3-integration/netanim_launcher.py) | Verified native replay lifecycle |
| [start_lab.sh](start_lab.sh) | Linux service startup |
| [simulation/browser_bridge.py](simulation/browser_bridge.py) | Windows browser transport |

Rescue results are saved under `results/rescue_<timestamp>_<id>/`. Inspect `rescue.json`, `console.log`, `ml_decisions.csv`, and the scenario's `ml-adaptive/` artifacts, including `hospital-ml-adaptive.xml` and `policy_timeline.csv`. Replay status, native acknowledgement files and NetAnim logs record playback separately from network execution. During execution, artifacts may still be in the worker's Linux staging directory; collection occurs at completion.

The Mininet path retains its own experiment results and database records. Historical logs are evidence of their named run, not current live state.

## Verification and tests

Saved connected-run evidence includes:

| Evidence | Recorded outcome |
| --- | --- |
| [Embedded Wokwi](docs/rescue-embedded-verified.json) | 49 received payloads matched; before p95 129.40 ms, after p95 10.21 ms; 20 post-transition receipts, zero late; verified 7:2:1 |
| [Public MQTT Wokwi](docs/rescue-wokwi-verified.json) | 39 received payloads matched; before p95 137.88 ms, after p95 10.82 ms; 26 post-transition receipts, zero late |
| [Native NetAnim](docs/rescue-netanim-verified.json) | Saved-run manual launch acknowledged exact trace/PID; topology and moving packets visually observed |
| [Mininet dashboard](docs/operations_live_verification.json) | Operations workflow verification |
| [Comparison report](results/COMPARISON.md) | Recorded Mininet trials and interpretation |

These are historical observations, not promised results for a new run. Automatic post-run NetAnim launch is implemented; the linked native playback evidence specifically records a manual launch of a completed trace.

Useful checks from the project directory:

```bash
mvn -f backend/pom.xml test
python3 -m unittest discover -s simulation -p 'test_measurements.py'
python3 -m unittest discover -s ns3-integration -p 'test_rescue_lifecycle.py'
python3 -m unittest discover -s ns3-integration -p 'test_netanim_launcher.py'
```

Run Python checks in the configured environment with its required dependencies. Mock-based lifecycle tests check software behavior; they do not establish measured network performance. The connected verification scripts [verify_rescue_embedded.py](ns3-integration/verify_rescue_embedded.py) and [verify_rescue_wokwi.py](ns3-integration/verify_rescue_wokwi.py) inspect source-specific completed evidence. The local verification script actively controls a run; do not launch it during someone else's presentation.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Page does not open | Run the launcher, use port 8083, and inspect service/bridge logs under runtime |
| Wokwi does not become ready | Internet access, iframe startup, source selection and fresh instance heartbeat; the app must not silently replace it with generated data |
| Public MQTT fails | Broker/gateway availability and configured topic; select embedded serial explicitly if that is the desired alternative |
| Run cannot start ns-3 | Confirm the additive scenario binary was built and restart the rescue agent |
| Sensor readings are accurate but late | Expected congestion demonstration; inspect sender/receiver identity and delay before applying QoS |
| Apply QoS gives no model decision yet | Allow the ten-second feature warmup; inspect missing windows, model health and fallback status |
| Delivery recovers at 1:1:1 | Class isolation can be enough; do not attribute that improvement to a protected ML decision |
| NetAnim has not opened during Run | Expected: native replay opens after trace completion, while live acquisition is shown in the dashboard |
| NetAnim remains loading/fails | Check trace existence, Qt/WSLg display, patched CLI build, native log and acknowledgement; large XML parsing can take up to the launcher timeout |
| Old dashboard is displayed | Rebuild Java resources and restart services; verify `/` versus `/operations` |
| Simulation falls behind wall clock | Keep the machine awake, reduce competing host load, and preserve the displayed lag and simulation-clock labels |
| Another run is active | Finish or stop it before starting a conflicting experiment; avoid running verification drivers alongside a demonstration |

Do not delete historical evidence to fix a UI problem. Consult [connected rescue notes](docs/CONNECTED_RESCUE.md) and [NetAnim documentation](ns3-integration/NETANIM_DEMO.md) for implementation-specific diagnosis.

## Presentation walkthrough

1. Open `/` and identify the **SIMULATION** label and selected sensor source.
2. Explain the path: device acquisition, bridge, ICU packet, bottleneck, receiver acknowledgement.
3. Click Run and show both the source reading and its received sequence/payload.
4. Show congestion and late delivery. Explain that the sensor itself remains accurate.
5. Apply adaptive QoS. Show real model inputs, prediction horizon, policy decision and verified scheduler change.
6. Show post-transition delay and on-time delivery. State whether the result used relaxed class isolation or the protected profile.
7. Open the completed NetAnim trace, clearly calling it recorded replay.
8. Open `/explain.html` for formulas and `/operations` for matched No QoS / Static / Adaptive comparisons.

**Are Wokwi, ns-3 and Mininet all connected in one chain?** Wokwi is connected to ns-3 through the bridge. Mininet is a separate preserved experiment path, not another hop in that run.

**Does adaptive QoS always beat static QoS?** No. Compare measured trials; static isolation may already be sufficient, and model errors or fallback can occur.

**Why does NetAnim start later?** It reads the completed trace. The executing ns-3 process and dashboard provide the live experiment first.

**Where are the previous instructions?** The historical Mininet README is preserved as [README.MININET.md](README.MININET.md); its old default-page wording is superseded by this README. Additional material: [operations dashboard](docs/OPERATIONS_DASHBOARD.md), [IoT integration](docs/IOT_INTEGRATION.md), [verification record](docs/VERIFICATION.md), and [presentation guide](docs/PRESENTATION_GUIDE.md).
