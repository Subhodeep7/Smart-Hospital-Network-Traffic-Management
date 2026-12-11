# Presentation walkthrough

## Your opening (30 seconds)

“We built a hospital IoT networking lab. ICU sensor traffic, laboratory transfers and guest traffic share a 10 Mbps link. Being connected is not enough: important data can arrive late when that link is congested. We compare a shared queue, fixed QoS and adaptive QoS, using real packets and measured results.”

Point at the topology. Explain that h1, h2 and h3 are separate Linux network namespaces. The sensors are software devices generating synthetic values. The network traffic, queues and control commands are real.

## Five-minute live demonstration

1. Run `START_NETWORK_LAB.ps1` before your talk. Open http://127.0.0.1:8083/. Confirm the Linux lab badge and READY/COMPLETE state. Keep the laptop awake and plugged in.
2. Show the three hosts, two switches, 10 Mbps bottleneck, TCP server and edge gateway. Say that every sensor packet crosses the bottleneck.
3. Select **Adaptive**, **90 seconds**, and click **Run experiment**. The three sensor rows should become online. Point to sequence numbers increasing, live readings and gateway-measured delay.
4. During LOW LOAD, explain that spare bandwidth can be borrowed. During OVERLOAD, point to utilization and the queue policy. High risk must persist for three fresh windows before protection is installed.
5. Explain the allocation: ICU retains 2 Mbps reserved share; its ceiling rises from 4 to 6 Mbps; guest borrowing is capped at 4 Mbps. This is software changing a Linux packet scheduler, not merely changing the chart.
6. During RECOVERY, explain five low scores and a 30-second cooldown. A 90-second run may end before relaxation; use a 120-second run to allow more recovery time. Do not promise an exact transition time.
7. Scroll to saved results and select a baseline, static and adaptive trial. Compare the recorded ICU delay curves. The table uses per-second summaries; it is not a clinical SLA.
8. Finish with the important observation: fixed class isolation can already protect this low-rate ICU stream. Adaptive control demonstrates changing spare-bandwidth allocation. Quote only improvements shown in `results/COMPARISON.md`.

For a longer demonstration, **Compare all 3 modes** executes matching workloads with shuffled mode order. At 90 seconds per mode, allow about five minutes. Do not restart services while a trial is active.

## A simple explanation of QoS

“Imagine one road with three queues. A shared queue treats all vehicles alike. Static QoS assigns each department a guaranteed opportunity to use bandwidth and lets it borrow unused space. Adaptive QoS watches conditions and changes borrowing limits. The road remains 10 Mbps: the controller cannot create extra capacity.”

Rate and ceiling are different. The sum of ceiling values can exceed 10 Mbps because they describe borrowing limits, not simultaneous guarantees. Netem's 5 ms delay remains configured in every mode. HTB is bandwidth scheduling, not a guarantee that every ICU packet meets a deadline.

## Explain the ML model in one minute

“Every second we collect network measurements. Ten consecutive seconds become 15 summary features. A Random Forest estimates whether the next five seconds will contain high utilization or ICU packet gaps. Three high scores trigger protection. Low scores and cooldown prevent rapid oscillation. If the model fails, static QoS remains available.”

Show the model report: its training/validation/test IDs are separate trials. Overlapping windows from a single trial are never randomly split across train and test. Report precision, recall and F1 as measured; the model has not been validated in a real hospital. It can miss a sudden overload onset because no past observation can guarantee advance knowledge of an unannounced traffic change.

## Likely questions and clear answers

| Question | Answer |
|---|---|
| Where is the IoT? | Three independent sensor processes send timestamped, sequenced UDP messages through the network to an edge gateway, database and live dashboard. |
| Is there physical hardware? | No. Devices are software emulations; values are synthetic. Packets and Linux queue operations are real. |
| Why not MQTT? | We used UDP to expose timing and packet gaps directly without retransmission. MQTT is a useful brokered pub/sub extension; its QoS delivery levels are different from bandwidth scheduling. |
| Why UDP for ICU traffic? | It lets us measure datagram timing without TCP ordering/retransmission hiding delivery behavior. UDP itself does not guarantee low latency or reliable delivery. |
| Why TCP for bulk transfers? | It models congestion-controlled transfers competing for the bottleneck. |
| What is advanced here? | The integration of namespace emulation, class scheduling, edge ingestion, measurement, prediction, stable feedback and audited actuation. |
| Is this SDN? | It is programmable local QoS with Open vSwitch bridging. We do not claim an external OpenFlow controller or distributed SDN control plane. |
| Why HTB? | It expresses hierarchical rate shares and borrowing ceilings. Strict priority can starve lower classes; fair queue/AQM mechanisms solve different scheduling problems. |
| Why not just static QoS? | Static is a strong baseline and may be sufficient for this ICU rate. Adaptive changes borrowing in response to predicted conditions; the experiment evaluates the trade-off. |
| What happens if ML fails? | Inference times out, failures open a circuit breaker, and policy selects static QoS. The dashboard identifies fallback predictions. |
| Is a reservation a delay guarantee? | No. End-to-end delay also depends on packet size, other queues, processing and scheduling. |
| Is the model accuracy conclusive? | No. Test trials are independent but use the same topology/workload family; cross-topology, larger-scale and real-device validation remain extensions. |
| How is delay measured? | Sender and gateway timestamps share the Linux host clock; their difference excludes HTTP forwarding time. Physical hosts would require clock synchronization. |
| What is not implemented? | Physical sensors, MQTT/CoAP, VLAN isolation, authenticated devices, production TLS and distributed controllers. These are extensions, not features to claim. |

## If the live demonstration is interrupted

Click Stop, wait until the agent is idle, then run again. If services are offline, run the launcher. Saved CSV/JSON results and `results/COMPARISON.md` remain available even if the browser cannot connect. Use the saved comparison plot for your explanation. Do not substitute invented measurements.

## Closing statement

“We demonstrated an end-to-end IoT data path and a measurable QoS control loop. The main lesson is that network performance is about timely delivery under contention, not just connectivity. Fixed isolation and adaptive allocation can be compared with evidence, including the cases where a simpler static policy is already enough.”

## Optional packet explanation

Open `docs/iot_sample.pcap` in Wireshark, or run `tcpdump -nn -A -r docs/iot_sample.pcap` in Ubuntu. Explain Ethernet → IPv4 → UDP → JSON, the destination gateway address and port 5010, and increasing device sequence numbers. This is a direct way to show that the sensor panel is backed by actual network messages.

## Reading the queue evidence

Open a completed adaptive trial's `tc_class.txt`. The parent should show `rate 10Mbit ceil 10Mbit`. When protection remains installed at capture time, class 1:10 shows `rate 2Mbit ceil 6Mbit`, class 1:20 shows `rate 4Mbit ceil 8Mbit`, and class 1:30 shows `rate 500Kbit ceil 4Mbit`. `tc_filter.json` maps 10.0.0.1 to 1:10 and 10.0.0.2 to 1:20; other packets use the default 1:30. `tc_qdisc.json` shows the netem leaf queues and their counters. This connects the controller's decision to the actual installed packet scheduler.
