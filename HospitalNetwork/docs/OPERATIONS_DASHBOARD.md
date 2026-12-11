# Hospital operations dashboard

The `/operations` page is the Mininet presentation dashboard. The default `/` page is the connected Wokwi/ns-3 sensor rescue demonstration. The original walkthrough remains at `/guided`. See the [current project README](../README.md) for startup and architecture.

## Run

Build the updated app with `mvn -f backend/pom.xml package`, then use the existing `START_NETWORK_LAB.cmd` launcher. Restart an already-running lab to load the updated Java resources and Python agent. On this Windows machine the browser URL is http://127.0.0.1:8083/operations.

1. Start a single experiment and click **Trigger ICU event**. The agent launches the fixed `icu_event.py` command inside Mininet h1. It sends JSON UDP to the gateway at 10.0.0.254:5011, across the existing s1-eth4 bottleneck. Sequence numbers are monotonically allocated by the agent, initialized from host microsecond time. Event traffic is separate from the high-rate ICU stream so it cannot create false sequence gaps in that stream.
2. Inspect the sender/receiver timestamps and measured one-way transit delay. An accepted send is not a receipt; the timeline distinguishes them. Queue residence time is unavailable and never derived from end-to-end delay.
3. Use **Replay all 3 modes** to call the existing comparison runner. Each mode uses the same duration, seed, traffic targets, fixed bottleneck and target event offsets at 10%, 45% and 80% of the trial. Actual send timestamps are recorded; scheduler jitter remains possible. Manual events are rejected by the agent during comparisons. The existing shuffled mode order is preserved.
4. Select a recorded packet and replay its transit at 1×. The motion duration is the recorded delay, with no artificial minimum. The route is schematic: intermediate hop timing is not observed. Very short transits may be shorter than one browser frame. Reduced-motion preferences disable animation.

## Evidence and measurement scope

- **Live:** Mininet UDP packets, gateway receipt timestamps, existing per-second telemetry, Linux qdisc counters/readback, trained model responses and successful/failed policy command audit records, when their services are available.
- **Synthetic:** software-device sensor values and the clinical event scenario. These are not medical readings.
- **Recorded playback:** packet animation and saved-trial charts. Neither is presented as current traffic.
- **Offline:** no generated results fill the charts. Connection loss explicitly marks retained values stale. Missing model service is labeled offline; existing static fallback is unchanged.
- ICU headline p50/p95 are nearest-rank percentiles over all unique received stream packets collected in that trial, including startup/tail packets. They are different from the older summary's percentiles of one-second p95 values. Per-second p50 and received payload throughput are saved separately from the existing telemetry schema. UDP payload throughput excludes protocol headers.
- Jitter and sequence-gap loss retain the existing definitions. Lab/guest throughput is ingress rate, not receiver goodput. Link utilization retains root-byte accounting.
- Queue readback verifies installed parent/leaf HTB rates and ceilings, leaf delay and queue limits against the existing profiles. Static and relaxed adaptive profiles share the same network configuration and are reported together. This read-only check does not modify policy, validate every filter, or prove an end-to-end deadline.
- Each prediction now saves the exact feature vector through the same feature builder. Older predictions without this field explicitly show unavailable inputs. The existing Random Forest, training, horizon, thresholds, hysteresis, circuit breaker and fallback behavior are unchanged.

New evidence lives in `results/experiment_ID/packet_evidence.json`. It contains the latest 200 stream receipts, bounded event receipts, event send records, full-trial stream statistics, per-second presentation measurements and a timestamped queue snapshot. The summary adds packet percentiles, received payload throughput, jitter and comparison provenance. Old results remain readable; unavailable fields remain blank.

The comparison cards require completed trials with matching seed/duration, the new fixed event schedule and no manual events. They do not claim adaptive always beats static. The original difference in aggregate queue capacity between shared and class-based modes remains.

## Additive API surface

- `POST /api/lab/event`: no client-controlled command, destination, host or sequence; rejects idle/comparison states.
- `GET /api/lab/evidence/{id}`: live snapshot for the active collector, otherwise saved evidence; missing old evidence is explicit.
- Existing run, comparison, stop, metrics, IoT, predictions, policy and result APIs are reused.

For Flyway-backed databases, migration V3 adds nullable prediction input JSON. The existing H2 lab profile uses Hibernate schema update. No model file, topology definition, traffic sender profile or QoS actuator policy was replaced.

## Verification on 18 November 2026

- Java: 19 tests passed; packaged successfully.
- UDP/measurement suite: 6 tests passed, including duplicate-safe packet percentiles and rejecting a readback with a reduced ICU reservation.
- Existing ML training suite: 6 tests passed in Ubuntu.
- Headless Edge: fixture tests passed for offline honesty, controls, event POST, comparison injection lock, desktop/mobile layout. Separately, real-backend browser checks passed for measured cards, packet inspector and recorded replay; screenshots are `operations-real-desktop.png` and `operations-real-mobile.png`.
- Real Mininet manual trial #51: event sequence 1795004953838601 received from 10.0.0.1 with measured 6.257 ms one-way delay.
- Matched 30-second trials #52/#53/#54: adaptive/no-QoS/static, seed 1843, all completed; all nine scheduled events arrived. Manual injection during comparison returned HTTP 409. All profiles passed network readback verification. Adaptive reached ADAPTIVE_PROTECT while retaining the 2 Mbps ICU reservation.
- Adaptive recorded both ML_SERVICE predictions and a FALLBACK_TIMEOUT. The dashboard distinguishes fallback proxies from Random Forest predictions. Exact 15-feature vectors were verified in the prediction API.

Machine-readable evidence: [operations_live_verification.json](operations_live_verification.json). These short integration runs establish functionality, not statistically conclusive performance superiority.
