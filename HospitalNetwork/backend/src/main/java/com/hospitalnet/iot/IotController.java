package com.hospitalnet.iot;

import com.hospitalnet.experiment.ExperimentService;
import com.hospitalnet.persistence.Experiment;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;
import java.time.Instant;
import java.time.Duration;
import java.util.*;

@RestController
@RequestMapping("/api/iot")
@RequiredArgsConstructor
public class IotController {
    private final IotRepository repository;
    private final ExperimentService experiments;

    public record Device(String id, String label, String unit, String trafficClass) {}
    private static final List<Device> DEVICES = List.of(
        new Device("icu-01", "ICU monitor (synthetic pulse)", "bpm", "ICU / h1"),
        new Device("lab-01", "Lab temperature sensor", "°C", "LAB / h2"),
        new Device("room-01", "Room temperature sensor", "°C", "GUEST / h3"));

    public record Input(@NotNull @Positive Long experimentId,
        @NotNull @Pattern(regexp = "icu-01|lab-01|room-01") String deviceId,
        @NotNull @PositiveOrZero Long sequenceNumber,
        @NotNull @DecimalMin("-100") @DecimalMax("300") Double sensorValue,
        @NotNull Instant sentAt, @NotNull Instant receivedAt,
        @NotNull @Pattern(regexp = "[0-9.]{7,15}") String sourceIp) {}

    @PostMapping("/readings")
    public IotReading ingest(@Valid @RequestBody Input input) {
        if (experiments.getById(input.experimentId()).getStatus() != Experiment.ExperimentStatus.RUNNING)
            throw new IllegalStateException("IoT readings require a running experiment");
        Instant now = Instant.now();
        if (input.sentAt().isAfter(input.receivedAt()) || input.sentAt().isBefore(input.receivedAt().minusSeconds(60))
                || input.receivedAt().isAfter(now.plusSeconds(5))
                || input.receivedAt().isBefore(now.minusSeconds(60)))
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Invalid or stale sensor timestamps");
        IotReading reading = new IotReading();
        reading.setExperimentId(input.experimentId());
        reading.setDeviceId(input.deviceId());
        reading.setSequenceNumber(input.sequenceNumber());
        reading.setSensorValue(input.sensorValue());
        reading.setSentAt(input.sentAt());
        reading.setReceivedAt(input.receivedAt());
        reading.setSourceIp(input.sourceIp());
        reading.setNetworkDelayMs(Duration.between(input.sentAt(), input.receivedAt()).toNanos() / 1e6);
        return repository.save(reading);
    }

    @GetMapping("/devices")
    public List<Map<String, Object>> devices(@RequestParam Long experimentId) {
        Experiment experiment = experiments.getById(experimentId);
        Instant cutoff = Instant.now().minusSeconds(10);
        return DEVICES.stream().map(device -> {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("device", device);
            IotReading latest = repository.findTopByExperimentIdAndDeviceIdOrderByReceivedAtDescIdDesc(
                experimentId, device.id()).orElse(null);
            result.put("latest", latest);
            result.put("status", latest == null ? "WAITING" :
                experiment.getStatus() == Experiment.ExperimentStatus.RUNNING && latest.getReceivedAt().isAfter(cutoff)
                    ? "ONLINE" : "OFFLINE");
            return result;
        }).toList();
    }
}
