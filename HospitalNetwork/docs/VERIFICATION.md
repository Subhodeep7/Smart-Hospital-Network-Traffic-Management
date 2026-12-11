# Verification record — 15 October 2026

The full system runs on this Windows computer through **Ubuntu 24.04 / WSL2**, using Mininet, Open vSwitch, Linux HTB/netem, Java 21 at runtime, and the persistent H2 lab profile. Java compilation/tests use installed JDK 23 with release 21.

## Automated checks

- **19 Java tests passed**: health, IoT lifecycle/input validation/page rendering, and 17 QoS tests covering hysteresis, cooldown, stale/repeated/incomplete/gapped telemetry, failed actuation, static fallback, disabled actuation, and stable queue transitions.
- **4 Windows Python tests passed**: sensor UDP → gateway HTTP forwarding; source/value validation; root/leaf tc accounting; ICU duplicate, jitter and sequence-gap measurement.
- **6 Ubuntu Python tests passed**: contiguous feature windows, exact horizon, trial boundaries, CSV text preservation, independent train/validation/test splits, and invalid single-class training rejection.
- Browser JavaScript syntax checked with Node.
- The packaged application returns health UP and serves the redesigned dashboard.

## Live integration checks

- Mininet connectivity check completed without packet loss on the installed WSL kernel.
- Real ICU UDP and concurrent TCP lab/guest traffic cross s1-eth4.
- Completed baseline trials show low-load ICU delay around 6–8 ms and substantial delay during overload, with utilization near capacity. Exact trial data are retained in `results/experiment_ID/`.
- Three sensor devices were observed ONLINE in the browser, with source addresses 10.0.0.1, .2 and .3 in persisted readings. Their values and sequences update during a trial.
- Browser inspection verified the topology, controls, rendered delay/load curves and IoT table; no JavaScript errors were reported during that inspection.
- Service stop/start was exercised. Stale PID reuse is checked against the command line before treating a process as a running project service.
- Transient local HTTP reset handling retries idempotent telemetry upserts and reads; experiment creation is not blindly replayed.

The model's actual split IDs and evaluation metrics are in `results/ml_report.json`. The final completed matched-mode comparison and queue evidence are in `results/COMPARISON.md` and `results/comparison.json`. Those files, rather than proposed benefits, are the evidence for reported performance.

## Earlier diagnostic runs

Trial 1 exposed a root-qdisc replacement problem; the actuator now explicitly rebuilds between trials and changes classes in place during adaptive transitions. Trial 3 ended early after a transient local API reset; it is marked partial and excluded from comparison. These records are retained rather than presented as completed experiments.

The older `docs/iot_smoke_results.json` is a 14 October loopback-only check, not a Mininet performance result. The current launcher and README supersede the earlier manual Windows-only demo instructions.

## Limits

Physical medical devices, clinical use, MQTT/CoAP, VLAN isolation, authenticated source identity, production TLS, and external OpenFlow control are not implemented. MySQL/Flyway is not the verified lab storage path. The model and measurements are specific to this small emulated topology; small repeated samples do not establish universal performance gains. The WSL VirtioProxy configuration does not reliably deliver localhost UDP, so UDP loopback unit tests run on Windows while real namespace traffic is verified in Linux.

## Packet-level evidence

`network_sample.pcap` contains a small capture from the actual s1-eth4 bottleneck. `iot_sample.pcap` contains six synthetic sensor datagrams on UDP 5010. Open them in Wireshark if available, or use `tcpdump -nn -A -r docs/iot_sample.pcap` in Ubuntu. Look for sources 10.0.0.1/.2/.3, destination 10.0.0.254, and JSON device ID, sequence, sensor value and timestamp. These captures contain only this project's generated lab traffic.

## Final model and live adaptive evidence

The frozen model is `rf-0908c3ea88`, trained on trials 4–9, validated on trial 10 and tested on trial 11. The held-out test contains 47 windows: precision 0.9545, recall 0.7000, F1 0.8077, ROC AUC 0.8824. The validation F1 is 0.6222, showing performance variability even on this small topology. Full confusion matrices and feature importances are in `results/ml_report.json`. These values supersede the earlier baseline-only model evaluation.

Comparison trial 14 exercised an actual inference timeout: the controller successfully applied STATIC_HTB, then successfully applied ADAPTIVE_PROTECT after subsequent high-risk ML predictions. The persisted prediction sources and `results/experiment_14/events.json` distinguish fallback from model inference. No failed command is treated as a successful transition.

The Windows start launcher was executed successfully after correcting Windows-to-WSL path conversion. It recognized already-running services and left the active trial intact. `docs/dashboard.png` is a screenshot of the live interface.

## WSL transport correction

The original 127.0.0.1 management path intermittently reset TCP connections even with retries; diagnostic trial 16 is incomplete and excluded. A local probe found 192.0.2.254 on Linux lo delivered both HTTP and UDP successfully. The integrated launcher now uses that Linux-only address for backend-agent-predictor traffic, while preserving Windows browser access on 127.0.0.1:8080. The final reference comparison uses only complete runs collected after this correction. Initial trials 12–15 remain as diagnostic evidence, including the real timeout/fallback audit.

The corrected internal backend endpoint passed 200 consecutive concurrent health requests with no errors; see `docs/management_transport_check.json`. A separate probe successfully delivered UDP through the same Linux loopback address. This management transport is independent of the measured Mininet data path.

## Resumed verification session

Trial 22 was stopped after one measurement window and is excluded. Its matching baseline workload was rerun as trial 23. The final comparison uses trials 17–21 and 23–26, giving three completed runs per mode with seeds 42, 43 and 44. There was a pause and service restart between the earlier and resumed runs; host CPU load and scheduling were not controlled. Treat the results as a reproducible teaching demonstration with stated limits, not a tightly controlled hardware benchmark.

The browser-facing dashboard and dynamically served comparison image both returned HTTP 200 after the restart. The final backend build again passed all 19 Java tests. Cold startup on this computer can take around two minutes; launch before starting the presentation.

## Final reference preflight

`simulation/verify_delivery.py` passed after generating the nine-trial comparison (IDs 17, 18, 19, 20, 21, 23, 24, 25, 26). The machine-readable result is `docs/delivery_check.json`. The report PNG was also inspected for readable axes, legends, overload shading and real trial curves.

Browser Run started adaptive trial 27, displayed all three IoT devices ONLINE and live model predictions. Browser Stop ended that trial, restored BASELINE, re-enabled Run and marked its result partial. It is excluded from the reference comparison.

A second browser-started adaptive demo (trial 28) completed its full 60 seconds with no agent error. Its live view showed three online devices and ADAPTIVE_PROTECT. The browser console contained no errors. Services were left running and idle for presentation.

Final robustness change: dashboard GET requests time out after ten seconds so a stalled WSL/browser connection cannot block polling indefinitely. Subsequent polling retries automatically. Launcher health probes also use bounded curl timeouts.

The final Windows browser endpoint is 127.0.0.1:8083. WSL's original 8080 forwarding became unreliable after restart; a loopback-only Windows HTTP bridge now carries requests over WSL stdio to 192.0.2.254:8081. The complete delivery preflight passed through this bridge, including the PNG and JSON report endpoints. The Linux listeners remain restricted. Earlier 8080 browser checks are historical; use the updated launcher and 8083 URL.

The updated Windows launcher was executed successfully and reused the owned bridge during a live experiment. Forty concurrent health requests through 127.0.0.1:8083 passed (docs/browser_bridge_check.json).

Browser-started adaptive trial 29 completed 60 seconds through the final 8083 bridge. The dashboard showed the saved result and returned to idle; the final preflight passed again through the same Windows URL.


## Guided UI update, 15 November 2026

HTML IDs and JavaScript syntax checked. Five guidance cases checked with Node: shared-queue overload, adaptive protection, recovery cooldown, interrupted saved trial, and offline agent. Browser verified live overload/recovery text, current-phase highlighting, sensor labels and expandable concept explanation; no console errors observed. Only HTML/CSS/JavaScript changed. Windows Maven launcher failed before building (Access is denied); the three assets were packaged into the existing runnable JAR with byte-for-byte verification, retaining the previous package as `backend/target/hospital-qos-before-guided-ui.jar`. No new Java test run is claimed for this UI-only update.
