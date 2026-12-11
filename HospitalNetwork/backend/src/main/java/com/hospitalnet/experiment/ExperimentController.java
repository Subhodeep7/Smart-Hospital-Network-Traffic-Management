package com.hospitalnet.experiment;

import com.hospitalnet.api.ExperimentStartRequest;
import com.hospitalnet.persistence.Experiment;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;

/**
 * T11: Experiment CRUD endpoints.
 *
 * GET  /api/experiments            – list all experiments
 * POST /api/experiments            – start new experiment
 * GET  /api/experiments/{id}       – get by id
 * PUT  /api/experiments/{id}/stop  – stop running experiment
 * GET  /api/experiments/running    – currently running experiment (or 404)
 */
@RestController
@RequestMapping("/api/experiments")
@RequiredArgsConstructor
public class ExperimentController {

    private final ExperimentService experimentService;

    @GetMapping
    public ResponseEntity<List<Experiment>> getAll() {
        return ResponseEntity.ok(experimentService.getAll());
    }

    @GetMapping("/running")
    public ResponseEntity<Experiment> getRunning() {
        Experiment running = experimentService.getRunning();
        return running != null ? ResponseEntity.ok(running) : ResponseEntity.notFound().build();
    }

    @GetMapping("/{id}")
    public ResponseEntity<Experiment> getById(@PathVariable Long id) {
        try {
            return ResponseEntity.ok(experimentService.getById(id));
        } catch (NoSuchElementException e) {
            return ResponseEntity.notFound().build();
        }
    }

    @PostMapping
    public ResponseEntity<Experiment> start(@Valid @RequestBody ExperimentStartRequest req) {
        return ResponseEntity.ok(experimentService.start(req));
    }

    @PutMapping("/{id}/stop")
    public ResponseEntity<Map<String, Object>> stop(@PathVariable Long id) {
        try {
            Experiment stopped = experimentService.stop(id);
            return ResponseEntity.ok(Map.of(
                    "id", stopped.getId(),
                    "status", stopped.getStatus().name(),
                    "endedAt", stopped.getEndedAt().toString()
            ));
        } catch (NoSuchElementException e) {
            return ResponseEntity.notFound().build();
        } catch (IllegalStateException e) {
            return ResponseEntity.badRequest().body(Map.of("error", e.getMessage()));
        }
    }
}
