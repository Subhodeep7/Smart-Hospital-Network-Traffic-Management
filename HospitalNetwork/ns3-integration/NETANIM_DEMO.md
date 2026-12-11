# ML-connected NetAnim demonstration

The verified replay is:

```text
/home/mitra/Hospital_IoT_QoS_ns3_demo/Hospital_IoT_QoS_ns3_demo/results/netanim_presentation/ml-adaptive/hospital-ml-adaptive.xml
```

Open NetAnim in Ubuntu:

```bash
cd /mnt/c/Users/mitra/downloads/NS3/netanim
./build/netanim
```

Click the folder icon, select the XML above, wait for parsing, and click Play. The hospital nodes have role-specific colors. The router label records the live predictor's risk and installed queue weights. At simulation time 45 seconds it becomes `ML risk=0.740 | W=7:2:1`; the protected router is colored red. This is an offline replay of a real ns-3 run, not a live connection from NetAnim to the model.

## Verified evidence

- Unchanged model: `rf-0908c3ea88`.
- 52 successful HTTP predictions with no fallback in `netanim_presentation`.
- Exact original ten-second feature extraction and float32 model inputs verified against the audit.
- Policy switch at 45 seconds: risk 0.74042744440955, weights 1:1:1 to 7:2:1.
- 113,559 packet events and 61 matching controller label updates in the NetAnim XML.
- Receiver PCAP measurements agree with telemetry within 0.0011 ms timestamp tolerance.
- NetAnim visually loaded the presentation topology and animated packets after WSL was restarted on 18 November 2026.
- The policy transition occurs during recovery; this proves integration, not predictive performance on the new topology.

Evidence files beside the XML: `ml_decisions.csv`, `policy_timeline.csv`, `telemetry.csv`, `flow_results.csv`, `netanim_link_verification.json`, and packet captures. The parent run folder contains `verification.json` and `manifest.json`.

## Reproduce inside Ubuntu

```bash
sudo ip address replace 192.0.2.254/32 dev lo
cd /home/mitra/Hospital_IoT_QoS_ns3_demo/Hospital_IoT_QoS_ns3_demo
python3 scripts/start_services.py
bash scripts/build_demo.sh
python3 scripts/run_demo.py --mode=all --scenario=hospital-phases --duration=60
```

The runner prints a new results directory and refuses to overwrite an existing trial. Verify it with `python3 scripts/verify_run.py <results-directory>`. Use `--scenario=original-udp` for the preserved UDP overload case. Modes are `baseline`, `static`, `ml-adaptive`, and `threshold-demo`; the last never claims to use ML.

The existing portal source is `/mnt/c/Users/mitra/Documents/Documents/ComputerNetworks_CaseStudy/HospitalNetwork/backend`; the unchanged predictor is `ml-service/serve.py` under the same HospitalNetwork directory. Its inference endpoint is `http://192.0.2.254:5001/predict`. The adapter imports `ml-service/train.py` and checks feature order, model hash, metadata, and configured risk thresholds.

On Windows, run `HospitalNetwork/START_NS3_DEMO.ps1` and use http://127.0.0.1:8084/ns3.html. Inside Ubuntu the portal is http://192.0.2.254:8080/ns3.html.

## Invisible NetAnim window

If NetAnim runs but its window is invisible and `/mnt/wslg/weston.log` reports `rdp_allocate_shared_memory` input/output errors, WSLg's display may need a restart. Save work in all Linux applications first: `wsl --shutdown` from PowerShell closes every WSL application. Then run the Windows launcher again and reopen NetAnim. This recovered the display in the verified session; restarting only NetAnim had not repaired the WSLg shared-memory failure.

## Minimal presentation page (18 November update)

The source page now has one **Run Test** button. The backend runs the same 60-second hospital-phases traffic in all modes, then loads and autoplays that run's ML-adaptive XML in NetAnim. The results table is withheld until native playback completes or the NetAnim window closes. A crash or launch failure is labelled explicitly. Pausing playback does not mark it complete; close the window to reveal results early.

The table compares FIFO, static QoS and ML adaptive for ICU, Lab and Guest. Threshold-demo logs remain available on disk, separately labelled. Class delay is weighted by received packet count; jitter by each flow's received-packet count minus one; throughput sums class flows over the same observation duration; loss uses lost/transmitted packets. TCP acknowledgement flows are excluded. ML counts and policy changes require the recorded predictor response and matching native controller acknowledgement.

### Installed and verified

The automatic-launch integration is installed in Ubuntu-24.04. Live browser run `run_20261118_034313_9b285f` passed: Run Test started the simulation, native NetAnim acknowledged the exact XML and process ID, playback completed naturally, and the browser displayed nine comparison rows and the audit download. Evidence is in `browser-natural-completion.json` beside this document and `results/run_20261118_034313_9b285f/verification.json` in the ns-3 project. All 52 predictor responses matched the unchanged model and their policy actions matched native controller acknowledgements; no fallback occurred. The policy changed at 45 seconds to 7:2:1 with risk 0.7404274444. Independent ICU PCAP checks passed for all four modes.

Final presentation run `run_20261118_034719_7a631f` also passed the live browser test with the cleaned native view: enlarged topology, grid hidden, packet metadata text hidden, moving packets visible, and actual risk/weights shown on the router. Closing NetAnim during playback produced `CLOSED` with no error and revealed the same run's results. Its browser evidence is `browser-verification.json`; screenshots are `minimal-results-verified.png` and `minimal-mobile-verified.png`. Both completion paths are verified. No remaining integration blocker was observed.

For daily use, only run `HospitalNetwork/START_NS3_DEMO.ps1` and open the page. The page disables Run Test while a simulation/replay is active and against an older worker without replay support. NetAnim is an offline replay of the completed simulation; finishing or closing its window releases the results table. Pausing does not. Automatic playback processes every event in 20 ms simulation-time batches; actual wall-clock duration depends on rendering speed.

To reinstall the integration from the project workspace in PowerShell:

```powershell
wsl -d Ubuntu-24.04 -u mitra -- python3 /mnt/c/Users/mitra/Documents/Documents/ComputerNetworks_CaseStudy/HospitalNetwork/ns3-integration/install_portal_replay.py
powershell -ExecutionPolicy Bypass -File .\HospitalNetwork\START_NS3_DEMO.ps1
```

The installer builds the existing NetAnim with `--trace`, `--ready-file`, and `--autoplay`, preserving original source backups as `.before-portal`. It refuses to interrupt an active simulation and only stops a worker whose saved PID matches the expected Python script. It copies the updated worker and launcher to the existing ns-3 project, then starts the existing services. It does not alter or retrain the ML model.

Open http://127.0.0.1:8084/ns3.html and click **Run Test**. Confirm the title of the opened NetAnim window matches the new run ID and `ml-adaptive`. Let playback finish, or close the window. The table should then appear. Run `python3 scripts/verify_run.py results/<new-run-id>` inside the ns-3 project. Inspect `netanim_ready.json`, `netanim_ready.json.finished` (natural completion only), `replay_status.json`, `netanim.log`, `ml-adaptive/ml_decisions.csv`, and `ml-adaptive/policy_timeline.csv` for the same run. The acknowledgement must match the XML's canonical path and native process PID.

Workspace-only verification (fixtures, not live simulation evidence):

```powershell
python -m unittest discover -s HospitalNetwork/ns3-integration -p test_netanim_launcher.py
node HospitalNetwork/ns3-integration/test_portal.cjs
```

Additional checks passed: seven Python replay-lifecycle tests; the Node portal contract test; Python compilation; and real-browser desktop/mobile layout tests. `test_minimal_browser.cjs` uses synthetic fixtures only. `browser_check.cjs` uses the actual portal and live predictor, starts a new comparison, and writes `browser-verification.json` and screenshots. Run it with `node --preserve-symlinks HospitalNetwork/ns3-integration/browser_check.cjs` from the workspace with Edge launch permission. Do not start another run manually during that test.

Interpretation: this verifies end-to-end ML integration, not an ns-3 accuracy score or an improvement over static QoS. The model switches during recovery in this scenario; static and ML aggregate metrics are therefore equal at the displayed precision. The separate threshold-demo is never counted as ML. Raw queues, drops, features, responses, policy decisions, XML and PCAP remain saved in each run directory.
