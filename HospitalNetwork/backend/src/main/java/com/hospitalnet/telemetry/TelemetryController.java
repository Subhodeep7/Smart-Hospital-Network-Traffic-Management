package com.hospitalnet.telemetry;

import com.hospitalnet.api.TelemetryIngestRequest;
import com.hospitalnet.persistence.TelemetryRecord;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

/**
 * REST endpoints for telemetry ingestion and metric queries.
 *
 * POST /api/telemetry              – ingest one metric window
 * GET  /api/metrics/latest         – most recent N records (global)
 * GET  /api/metrics/latest/{expId} – most recent N records for one experiment
 */
@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
@Slf4j
public class TelemetryController {

    private final TelemetryService telemetryService;

    /** T11: POST /api/telemetry — ingest one 1-second window from the monitor script */
    @PostMapping("/telemetry")
    public ResponseEntity<Map<String, Object>> ingest(
            @Valid @RequestBody TelemetryIngestRequest req) {
        TelemetryRecord saved = telemetryService.ingest(req);
        return ResponseEntity.ok(Map.of(
                "id", saved.getId(),
                "windowStart", saved.getWindowStart().toString(),
                "experimentId", saved.getExperimentId()
        ));
    }

    /** T11: GET /api/metrics/latest?n=60 — most recent N records */
    @GetMapping("/metrics/latest")
    public ResponseEntity<List<TelemetryRecord>> getLatest(
            @RequestParam(defaultValue = "60") int n) {
        return ResponseEntity.ok(telemetryService.getLatest(Math.min(n, 300)));
    }

    /** GET /api/metrics/latest/{experimentId}?n=60 */
    @GetMapping("/metrics/latest/{experimentId}")
    public ResponseEntity<List<TelemetryRecord>> getLatestForExperiment(
            @PathVariable Long experimentId,
            @RequestParam(defaultValue = "60") int n) {
        return ResponseEntity.ok(
                telemetryService.getLatestForExperiment(experimentId, Math.min(n, 300)));
    }

    /** GET /api/metrics/{experimentId} — full experiment history */
    @GetMapping("/metrics/{experimentId}")
    public ResponseEntity<List<TelemetryRecord>> getForExperiment(
            @PathVariable Long experimentId) {
        return ResponseEntity.ok(telemetryService.getForExperiment(experimentId));
    }
}
