# Connected sensor rescue

Open http://127.0.0.1:8083/ after the existing Windows lab launcher. The root page is the minimal ns-3 rescue experiment; /operations preserves the Mininet evidence dashboard; /guided preserves the original UI. /explain.html documents actual model code, features, thresholds, formulas and limitations. /sensor-setup.html provides configured Wokwi firmware and setup.

Wokwi -> public MQTT -> backend bridge -> ICU UDP in real-time ns-3 -> receiver -> MQTT acknowledgement. Public MQTT carries synthetic values only. Wokwi must show a fresh heartbeat before its Run button is available. No silent synthetic fallback.

Local synthetic source validation is saved in docs/rescue-local-verified.json. In that actual ns-3 run the before p95 was 131.83 ms and after p95 9.36 ms, with zero late readings after the two-second transition. Source payloads matched receiver payloads. The model chose HOLD with 1:1:1 weights: class isolation restored delivery. This is not evidence that ML outperformed static QoS. Interactive before/after is not a matched comparison; the Mininet dashboard retains controlled replay.

The public Wokwi gateway initially failed, then recovered on restart. The complete Wokwi -> public MQTT -> ns-3 -> receiver path was verified in run rescue_20261118_184129_96c7ce. Evidence: docs/rescue-wokwi-verified.json. All 39 received payloads matched the source. Before protection: 12 received, 10 late, p95 137.876481 ms. After the two-second transition: 26 received, zero late, p95 10.818081 ms. Native queue readback confirmed 7:2:1 weights; the actual model selected PREDICTED_CONGESTION before actuation. These delays exclude MQTT transport. Wokwi pacing was slower than wall-clock 1 Hz, and simulator lag was shown explicitly.

The Wokwi browser circuit is unsaved; keep its tab open. The persistent configured firmware is available from the setup page, so a closed tab can be recreated without a private gateway.

Original Mininet topology, HTB ICU guarantee and model policy thresholds remain intact. The additive ns-3 scenario uses the existing weighted DRR implementation and does not claim the Linux HTB bandwidth reservation. Queue waiting time is not measured. Sensor delay is one-way ns-3 simulation-clock delay, excluding public MQTT/cloud transport.

Build: mvn -f backend/pom.xml package. ns-3 additive build: python3 ns3-integration/build_rescue.py inside the existing WSL installation. start_lab.sh starts the rescue agent when its binary is present. Run artifacts, packet events, model inputs, console logs and existing traces are preserved under results/rescue_*.

Post-run lifecycle fix: a trailing sensor packet could arrive after the simulator exited and terminate the MQTT callback thread. The bridge now safely ignores that boundary packet, restores saved evidence after restart, and continues receiving heartbeats. Three regression tests cover exited processes, broken pipes and normal injection. Wokwi connected / Run enabled was verified after restart.


## Integrated hospital circuit
The dashboard now uses Wokwi's experimental embedding prototype (https://github.com/wokwi/wokwi-embed-example), with a dedicated ESP32/DHT22 hospital diagram. Run boots the circuit through its MessagePort interface, waits for an instance-specific public MQTT heartbeat, then launches ns-3 and sends START. The bounded startup timeout is 90 seconds, with one reconnect attempt after 35 seconds. It never starts ns-3 when that circuit is missing. Natural completion pauses the embedded sensor; the next Run restarts it. The former Weather Logger tab is no longer used by this flow.

The prototype's public example client identifier is used as published by Wokwi. This is an experimental interface, not a stable production SDK. Message origins and frame sources are checked; command acknowledgements have deadlines. All sensor data remains synthetic. The DHT22 measures room temperature/humidity, not patient vital signs.


The default transport is now direct serial from the embedded Wokwi ESP32, relayed through /api/rescue/sensor-event into the identical ns-3 injector. Public MQTT remains explicitly selectable; its gateway can be unavailable. The default does not need Wi-Fi, a private gateway or a separate Wokwi project tab. This is actual simulated DHT22 acquisition, not the local synthetic generator. Receiver acknowledgements return through the serial command channel. Four bridge lifecycle/instance regression tests pass. The source dropdown and path label identify each transport.

Verified single-click embedded run: rescue_20261118_190246_f67610; 49 received sensor payloads matched, before p95 129.404481 ms, after p95 10.209281 ms, 20 post-transition receipts and zero late. Native readback 7:2:1. Sensor automatically paused on completion. Evidence: docs/rescue-embedded-verified.json.

Repeat startup verified through the same Run button: rescue_20261118_190426_7e3a11 delivered 20 matching sensor packets. Stop terminated ns-3 and the embedded sensor paused automatically. Run became enabled again. This short lifecycle check was intentionally stopped before applying protection; the preceding full rescue evidence remains in docs/rescue-embedded-verified.json.


## NetAnim integration
Run requests now default to openNetAnim=true. After ns-3 exits and the completed trace is saved, the bridge launches the existing native NetAnim with that same run XML and autoplay. The UI labels it recorded replay, shows parsing/open/finished/failure states, and provides Open NetAnim replay for completed runs. Loading success requires the native acknowledgement to match both canonical XML path and process ID. Each launch has a unique acknowledgement so closed or finished runs can be reopened. Only replay windows created by this worker are replaced; manually opened windows are untouched.

Verified saved-run launch: rescue_20261118_194225_29cde0, native PID 60871, loaded=true, autoplay=true. Hospital topology and moving packets were visually observed. Evidence: docs/rescue-netanim-verified.json. Nine launcher lifecycle tests pass. NetAnim is not the live simulation; use the dashboard during acquisition, then inspect the completed trace in NetAnim.
