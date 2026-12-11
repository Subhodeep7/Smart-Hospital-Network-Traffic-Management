async function pollIotDevices() {
    const message = document.getElementById('iot-message');
    const rows = document.getElementById('iot-devices');
    try {
        const running = await fetch('/api/experiments/running');
        if (running.status === 404) {
            rows.replaceChildren();
            message.textContent = 'No running experiment. Start one, then launch the IoT gateway and sensors.';
            return;
        }
        if (!running.ok) throw new Error('Experiment status unavailable');
        const experiment = await running.json();
        const response = await fetch('/api/iot/devices?experimentId=' + experiment.id);
        if (!response.ok) throw new Error('Device status unavailable');
        const devices = await response.json();
        rows.replaceChildren();
        for (const item of devices) {
            const tr = document.createElement('tr');
            const reading = item.latest;
            const values = [item.device.label, item.device.trafficClass, item.status,
                reading ? reading.sensorValue.toFixed(2) + ' ' + item.device.unit : '—',
                reading ? reading.networkDelayMs.toFixed(2) + ' ms' : '—',
                reading ? reading.sequenceNumber : '—'];
            for (const value of values) {
                const td = document.createElement('td');
                td.textContent = value;
                tr.appendChild(td);
            }
            rows.appendChild(tr);
        }
        message.textContent = 'Experiment #' + experiment.id + ' · ' +
            devices.filter(d => d.status === 'ONLINE').length + '/3 devices online';
    } catch (error) {
        rows.replaceChildren();
        message.textContent = 'IoT telemetry unavailable — retrying shortly.';
    } finally {
        setTimeout(pollIotDevices, 3000);
    }
}
pollIotDevices();
