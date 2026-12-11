# Measured network comparison

Generated from completed real Mininet trials on this computer. Mode order was shuffled; seeds, duration, traffic targets and topology were matched. This is a small same-topology experiment, not a statistical claim of universal superiority.

| Mode | Trial IDs | Median overload window-p95 (ms) | Range across trial medians (ms) | Mean gap loss (%) | Mean load (%) |
|---|---|---:|---:|---:|---:|
| NONE | 18, 23, 25 | 174.74 | 166.75–175.34 | 0.108 | 62.6 |
| STATIC | 17, 21, 26 | 6.85 | 6.83–7.31 | 0.000 | 62.8 |
| ADAPTIVE | 19, 20, 24 | 6.91 | 6.72–7.33 | 0.000 | 62.5 |

![Actual matched trial time series](comparison.png)

## Interpretation

The plotted delay is the p95 within each received one-second window. The table first takes the median of overload-window p95 values within each trial, then the median across trials. It is not the p95 across all packets. Gap loss is a sequence estimate and mean load includes low-load and recovery phases.

Baseline uses one shared finite queue. Static and adaptive use separate class queues. Both class-based modes reserve 2 Mbps for the 200 kbps ICU stream, so static may already keep ICU latency low. Adaptive additionally changes borrowing limits; a small latency difference does not prove it is better than static.

Queue capacity differs in aggregate: one 100-packet leaf for baseline versus three 100-packet leaves for class-based modes. Fixed bottleneck delay stays 5 ms. Background rate fields are ingress rates, not delivered application goodput.

## Audited adaptive actions

- Trial 19: PREDICTED_CONGESTION → ADAPTIVE_PROTECT (success); ML_UNAVAILABLE_STATIC_FALLBACK → STATIC_HTB (success).
- Trial 20: PREDICTED_CONGESTION → ADAPTIVE_PROTECT (success).
- Trial 24: PREDICTED_CONGESTION → ADAPTIVE_PROTECT (success); ML_UNAVAILABLE_STATIC_FALLBACK → STATIC_HTB (success).

## IoT evidence

- Trial 18 (NONE): 3/3 devices recorded; sources 10.0.0.1, 10.0.0.2, 10.0.0.3.
- Trial 17 (STATIC): 3/3 devices recorded; sources 10.0.0.1, 10.0.0.2, 10.0.0.3.
- Trial 19 (ADAPTIVE): 3/3 devices recorded; sources 10.0.0.1, 10.0.0.2, 10.0.0.3.

## Raw evidence

- Trial 17: [CSV](experiment_17/metrics.csv), [queue classes](experiment_17/tc_class.txt), [policy events](experiment_17/events.json), [IoT](experiment_17/iot_devices.json).
- Trial 18: [CSV](experiment_18/metrics.csv), [queue classes](experiment_18/tc_class.txt), [policy events](experiment_18/events.json), [IoT](experiment_18/iot_devices.json).
- Trial 19: [CSV](experiment_19/metrics.csv), [queue classes](experiment_19/tc_class.txt), [policy events](experiment_19/events.json), [IoT](experiment_19/iot_devices.json).
- Trial 20: [CSV](experiment_20/metrics.csv), [queue classes](experiment_20/tc_class.txt), [policy events](experiment_20/events.json), [IoT](experiment_20/iot_devices.json).
- Trial 21: [CSV](experiment_21/metrics.csv), [queue classes](experiment_21/tc_class.txt), [policy events](experiment_21/events.json), [IoT](experiment_21/iot_devices.json).
- Trial 23: [CSV](experiment_23/metrics.csv), [queue classes](experiment_23/tc_class.txt), [policy events](experiment_23/events.json), [IoT](experiment_23/iot_devices.json).
- Trial 24: [CSV](experiment_24/metrics.csv), [queue classes](experiment_24/tc_class.txt), [policy events](experiment_24/events.json), [IoT](experiment_24/iot_devices.json).
- Trial 25: [CSV](experiment_25/metrics.csv), [queue classes](experiment_25/tc_class.txt), [policy events](experiment_25/events.json), [IoT](experiment_25/iot_devices.json).
- Trial 26: [CSV](experiment_26/metrics.csv), [queue classes](experiment_26/tc_class.txt), [policy events](experiment_26/events.json), [IoT](experiment_26/iot_devices.json).

Training and held-out evaluation are recorded separately in [ml_report.json](ml_report.json). The comparison trials were collected after training and were not used to fit the frozen model.

Collection note: the session was paused and services restarted between parts of this comparison. Trial 22 was stopped and excluded; trial 23 repeats its seed/mode/duration. Host CPU load was not controlled. Matching workload settings does not eliminate timing variation on a shared computer.
