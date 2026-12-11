# Examiner demo: click, observe, explain

Open http://127.0.0.1:8083/ and wait for LINUX NETWORK LAB.

Opening: "We emulate three hospital departments sharing a 10 Mbps network. Software sensors send real UDP packets, while TCP transfers compete for bandwidth. We measure congestion and compare three QoS policies."

Use duration 60 seconds and seed 42 for every mode. Run one mode at a time: Baseline, Static, Adaptive. Compare all 3 modes also works, but deliberately shuffles their order.

| During each run | Point to | Say |
|---|---|---|
| First 12 seconds: LOW LOAD | IoT devices and sequence numbers | These readings arrive from three separate virtual hosts through an edge gateway. Increasing sequence numbers show new messages. |
| About 12-39 seconds: OVERLOAD | Utilization and ICU latency graphs | Bulk traffic targets exceed our 10 Mbps link. Actual throughput remains constrained; excess demand creates queueing and sometimes drops. |
| About 39-60 seconds: RECOVERY | Utilization and latency falling | We reduce competing traffic. The queue can drain; delay usually returns toward its low-load value. |

## What each mode proves

Baseline: one shared queue. Critical packets compete with bulk packets and can wait behind them.

Static: separate HTB classes reserve bandwidth. ICU has a 2 Mbps configured share and 4 Mbps borrowing ceiling. The measurement stream sends about 200 kbps of UDP payload, so this reservation already protects it well.

Adaptive: starts with the same class reservations. The Random Forest uses ten consecutive measurement seconds to estimate congestion risk over the next five seconds. Three consecutive fresh scores at least 0.70 trigger ADAPTIVE_PROTECT. ICU ceiling changes from 4 to 6 Mbps; guest ceiling changes from 10 to 4 Mbps, and guest reservation from 1 to 0.5 Mbps. Point to the successful event in the controller panel as evidence of actual actuation.

If no protection transition appears, report what actually happened. The model can miss sudden changes; an inference failure uses static fallback. Five low scores below 0.30 plus a 30-second cooldown govern relaxation; a short run may end first.

## Explain the measurements correctly

- ICU window p95: 95% of received measurement packets in that second had no greater delay. It is not a percentile across the entire experiment.
- Sequence-gap loss: an estimate from packet sequence gaps; it is not a perfect end-to-end loss counter.
- Utilization: bytes sent by the bottleneck's root queue relative to its 10 Mbps capacity.
- Prediction risk: model output, not measured packet loss and not a clinical probability.
- The dedicated ICU measurement stream supplies dense timing samples. The low-rate IoT device rows separately show sensor readings crossing the same network.
- Devices become OFFLINE after a completed experiment because their generators stop. The services stay running and saved charts remain available.

Conclusion: "Our experiment demonstrates that class-based QoS protects low-rate critical traffic under bulk load. Adaptive control additionally changes borrowing limits automatically. This workload does not establish that ML has lower latency than static QoS."

For replay, select the saved trial buttons in Measured trial results. The controller profile is current network state; the event list and charts belong to the selected experiment. The Verified comparison snapshot is the earlier fixed reference experiment, not the just-finished run.

## Demonstration completed on 12 November 2026

Same seed 42 and 60-second workload in all three modes. One run per mode; these are observations, not a statistical performance claim.

| Trial | Mode | Median overload window-p95 delay (ms) | Mean overload utilization | Mean overload gap loss |
|---|---|---:|---:|---:|
| 31 | NONE | 158.47 | 98.5% | 1.50% |
| 32 | STATIC | 6.40 | 98.6% | 1.15% |
| 33 | ADAPTIVE | 6.50 | 98.1% | 1.65% |

Adaptive trial 33 recorded successful static fallback and subsequent ADAPTIVE_PROTECT. Nonzero gap-loss estimates occurred in this session, including with QoS: claim delay protection, not guaranteed zero loss. The delay statistic is the median of one-second p95 values during overload. Saved charts can be revisited with trial buttons #31, #32 and #33.
