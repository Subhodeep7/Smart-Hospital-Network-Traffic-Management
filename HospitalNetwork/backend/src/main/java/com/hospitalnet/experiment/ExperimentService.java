package com.hospitalnet.experiment;

import com.hospitalnet.api.ExperimentStartRequest;
import com.hospitalnet.persistence.Experiment;
import com.hospitalnet.persistence.ExperimentRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.NoSuchElementException;
import java.util.Random;

@Service
@RequiredArgsConstructor
@Slf4j
public class ExperimentService {

    private final ExperimentRepository experimentRepository;
    private final com.hospitalnet.qos.PolicyService policyService;

    @org.springframework.context.event.EventListener(org.springframework.boot.context.event.ApplicationReadyEvent.class)
    public synchronized void recoverInterruptedTrial() {
        experimentRepository.findTopByStatusOrderByStartedAtDesc(Experiment.ExperimentStatus.RUNNING).ifPresent(exp -> {
            exp.setStatus(Experiment.ExperimentStatus.FAILED);
            exp.setEndedAt(Instant.now());
            exp.setNotes("Interrupted by backend restart; start a new trial.");
            experimentRepository.save(exp);
        });
    }

    public synchronized Experiment start(ExperimentStartRequest req) {
        // Enforce single active experiment at a time
        experimentRepository.findTopByStatusOrderByStartedAtDesc(Experiment.ExperimentStatus.RUNNING)
                .ifPresent(e -> {
                    throw new IllegalStateException(
                            "Experiment " + e.getId() + " is already running. Stop it first.");
                });

        long seed = req.getTrafficSeed() != null
                ? req.getTrafficSeed()
                : new Random().nextLong();

        Experiment exp = Experiment.builder()
                .qosMode(req.getQosMode())
                .label(req.getLabel() != null ? req.getLabel()
                        : req.getQosMode().name() + " trial")
                .trafficSeed(seed)
                .startedAt(Instant.now())
                .status(Experiment.ExperimentStatus.RUNNING)
                .notes(req.getNotes())
                .build();

        Experiment saved = experimentRepository.save(exp);
        try {
            policyService.initializeForExperiment(saved.getId(), saved.getQosMode());
        } catch (RuntimeException ex) {
            saved.setStatus(Experiment.ExperimentStatus.FAILED);
            saved.setEndedAt(Instant.now());
            experimentRepository.save(saved);
            throw ex;
        }
        log.info("Experiment started: id={} mode={} seed={}", saved.getId(), saved.getQosMode(), seed);
        return saved;
    }

    public synchronized Experiment stop(Long id) {
        Experiment exp = experimentRepository.findById(id)
                .orElseThrow(() -> new NoSuchElementException("Experiment not found: " + id));
        if (exp.getStatus() != Experiment.ExperimentStatus.RUNNING) {
            throw new IllegalStateException("Experiment " + id + " is not running.");
        }
        policyService.teardownExperiment(id);
        exp.setStatus(Experiment.ExperimentStatus.STOPPED);
        exp.setEndedAt(Instant.now());
        log.info("Experiment stopped: id={}", id);
        return experimentRepository.save(exp);
    }

    public List<Experiment> getAll() {
        return experimentRepository.findAllByOrderByStartedAtDesc();
    }

    public Experiment getById(Long id) {
        return experimentRepository.findById(id)
                .orElseThrow(() -> new NoSuchElementException("Experiment not found: " + id));
    }

    public Experiment getRunning() {
        return experimentRepository.findTopByStatusOrderByStartedAtDesc(
                Experiment.ExperimentStatus.RUNNING).orElse(null);
    }
}
