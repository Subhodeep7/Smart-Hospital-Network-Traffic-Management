# IoT implementation

The integrated launcher automatically starts all three sensors and the gateway for every trial. Use `START_NETWORK_LAB.ps1`, then Run in the dashboard. See [README](../README.md) for the full architecture and setup; do not run a second standalone topology alongside the agent.

| Device | Host | Synthetic value | Network class |
|---|---|---|---|
| icu-01 | 10.0.0.1 / h1 | Pulse, bpm | ICU |
| lab-01 | 10.0.0.2 / h2 | Refrigerator temperature, °C | LAB |
| room-01 | 10.0.0.3 / h3 | Room temperature, °C | GUEST |

Each device sends JSON once per second to 10.0.0.254:5010 over UDP. The gateway verifies device/source IP, sequence type, finite value and timestamp, then forwards via a bounded asynchronous queue to `POST /api/iot/readings`. The Java backend requires a running experiment and saves the reading. `GET /api/iot/devices?experimentId=ID` supplies the dashboard. The lab profile uses persistent H2; MySQL is optional and not required by the launcher.

The gateway's receive timestamp excludes HTTP forwarding time. Device status becomes OFFLINE after ten seconds without a recent reading. Offline after a completed trial is expected. All values are synthetic, and source-IP validation is not cryptographic authentication.

The separate high-rate ICU stream uses UDP port 5005 and a binary sequence/timestamp header for network metrics. Device sequences are displayed as evidence of ongoing messages; the dedicated ICU collector calculates the sequence-gap loss estimate.

Windows socket integration tests: `python -m unittest discover -s simulation -p "test_*.py"`. Full network evidence: each `results/experiment_ID/iot_devices.json` contains readings with actual namespace source addresses. `iot_gateway.log` reports malformed packets or dropped HTTP forwards. There is no durable delivery guarantee or automatic replay; MQTT, CoAP and durable edge storage remain possible extensions.
