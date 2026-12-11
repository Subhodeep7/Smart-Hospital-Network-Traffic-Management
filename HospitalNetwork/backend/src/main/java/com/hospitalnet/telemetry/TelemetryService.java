package com.hospitalnet.telemetry;

import com.hospitalnet.api.TelemetryIngestRequest;
import com.hospitalnet.persistence.TelemetryRecord;
import com.hospitalnet.persistence.TelemetryRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.Optional;

@Service
@RequiredArgsConstructor
@Slf4j
public class TelemetryService {

    private final TelemetryRepository telemetryRepository;
    private final com.hospitalnet.persistence.ExperimentRepository experimentRepository;

    public synchronized TelemetryRecord ingest(TelemetryIngestRequest req) {
        var experiment = experimentRepository.findById(req.getExperimentId()).orElseThrow();
        if (experiment.getStatus() != com.hospitalnet.persistence.Experiment.ExperimentStatus.RUNNING)
            throw new IllegalStateException("Telemetry requires a running experiment");
        req.setWindowStart(req.getWindowStart().truncatedTo(java.time.temporal.ChronoUnit.SECONDS));
        TelemetryRecord incoming = TelemetryRecord.builder()
                .experimentId(req.getExperimentId())
                .windowStart(req.getWindowStart())
                .icuDelayMeanMs(req.getIcuDelayMeanMs())
                .icuDelayP95Ms(req.getIcuDelayP95Ms())
                .icuJitterMs(req.getIcuJitterMs())
                .icuLossRate(req.getIcuLossRate())
                .icuPacketsReceived(req.getIcuPacketsReceived())
                .icuPacketsExpected(req.getIcuPacketsExpected())
                .labThroughputMbps(req.getLabThroughputMbps())
                .guestThroughputMbps(req.getGuestThroughputMbps())
                .bottleneckUtilization(req.getBottleneckUtilization())
                .queueBacklogBytes(req.getQueueBacklogBytes())
                .queueBacklogPackets(req.getQueueBacklogPackets())
                .qdiscBytesSent(req.getQdiscBytesSent())
                .qdiscDrops(req.getQdiscDrops())
                .qdiscOverlimits(req.getQdiscOverlimits())
                .activePolicy(req.getActivePolicy())
                .build();
        TelemetryRecord record = telemetryRepository.findByExperimentIdAndWindowStart(
                req.getExperimentId(), req.getWindowStart()).orElse(incoming);
        if (record != incoming) {
            org.springframework.beans.BeanWrapper source = new org.springframework.beans.BeanWrapperImpl(incoming);
            org.springframework.beans.BeanWrapper target = new org.springframework.beans.BeanWrapperImpl(record);
            for (java.beans.PropertyDescriptor field : source.getPropertyDescriptors()) {
                String name = field.getName();
                if (name.equals("class") || name.equals("id")) continue;
                Object value = source.getPropertyValue(name);
                if (value != null) target.setPropertyValue(name, value);
            }
        }
        TelemetryRecord saved = telemetryRepository.save(record);
        log.debug("Telemetry ingested: experimentId={} windowStart={} util={}",
                saved.getExperimentId(), saved.getWindowStart(), saved.getBottleneckUtilization());
        return saved;
    }

    public List<TelemetryRecord> getLatest(int n) {
        return telemetryRepository.findLatestN(n);
    }

    public List<TelemetryRecord> getLatestForExperiment(Long experimentId, int n) {
        return telemetryRepository.findCompleteWindows(experimentId, n);
    }

    public List<TelemetryRecord> getForExperiment(Long experimentId) {
        return telemetryRepository.findByExperimentIdOrderByWindowStartAsc(experimentId);
    }

    public Optional<TelemetryRecord> getLatestRecord(Long experimentId) {
        return telemetryRepository.findTopByExperimentIdOrderByWindowStartDesc(experimentId);
    }

    /** Retrieve records in a time window — used for ML feature engineering */
    public List<TelemetryRecord> getWindow(Long experimentId, Instant from, Instant to) {
        return telemetryRepository.findWindowForFeatures(experimentId, from, to);
    }
}
