package com.hospitalnet.prediction;

import com.hospitalnet.persistence.PredictionRecord;
import com.hospitalnet.persistence.PredictionRepository;
import com.hospitalnet.persistence.TelemetryRecord;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.reactive.function.client.WebClientRequestException;
import reactor.core.publisher.Mono;

import java.time.Duration;
import java.time.Instant;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalDouble;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * T16 — HTTP client for the Python ML inference service.
 *
 * Implements:
 * - 500 ms timeout on each HTTP call
 * - Fallback to static threshold rule when ML is unavailable
 * - Circuit breaker: after 3 consecutive failures, pause ML calls for 60 s
 * - All predictions persisted to PredictionRecord table
 */
@Component
@RequiredArgsConstructor
@Slf4j
public class PredictionClient {

    private final PredictionRepository predictionRepository;

    @Value("${ml.service.url:http://localhost:5001}")
    private String mlServiceUrl;

    @Value("${ml.service.timeout-ms:500}")
    private long timeoutMs;

    @Value("${ml.circuit-breaker.failure-threshold:3}")
    private int circuitBreakerFailureThreshold;

    @Value("${ml.circuit-breaker.pause-seconds:60}")
    private long circuitBreakerPauseSeconds;

    /** Fallback threshold: utilization > this → predict congestion */
    @Value("${ml.fallback.utilization-threshold:0.85}")
    private double fallbackUtilizationThreshold;

    // ── Circuit breaker state ─────────────────────────────────────────────────
    private final AtomicInteger consecutiveFailures = new AtomicInteger(0);
    private final AtomicLong circuitOpenUntil = new AtomicLong(0L);

    // ── Main prediction entry point ───────────────────────────────────────────

    /**
     * Predict congestion risk from a recent window of telemetry records.
     * Falls back gracefully if ML service is unavailable.
     *
     * @param window     last N telemetry records (up to 10)
     * @param experimentId for persistence
     */
    public PredictionResult predict(List<TelemetryRecord> window, Long experimentId) {
        // Check circuit breaker
        if (isCircuitOpen()) {
            log.warn("ML circuit breaker OPEN — using static fallback");
            return persist(buildStaticFallback(window), experimentId, window);
        }

        Map<String, Object> features = buildFeatures(window);
        long start = System.currentTimeMillis();

        try {
            WebClient client = WebClient.builder()
                    .baseUrl(mlServiceUrl)
                    .build();

            @SuppressWarnings("unchecked")
            Map<String, Object> response = client.post()
                    .uri("/predict")
                    .bodyValue(features)
                    .retrieve()
                    .bodyToMono(Map.class)
                    .timeout(Duration.ofMillis(timeoutMs))
                    .block();

            long latency = System.currentTimeMillis() - start;
            double risk = ((Number) response.get("congestion_risk")).doubleValue();
            if (!Double.isFinite(risk) || risk < 0 || risk > 1) throw new IllegalStateException("Invalid ML risk");
            if (!Boolean.TRUE.equals(response.get("model_loaded"))) throw new IllegalStateException("No trained model loaded");
            consecutiveFailures.set(0);
            String modelVersion = (String) response.getOrDefault("model_version", "unknown");

            PredictionResult result = new PredictionResult(
                    risk, risk >= 0.70, PredictionResult.Source.ML_SERVICE, latency, modelVersion);
            log.debug("ML prediction: risk={} latency={}ms", risk, latency);
            return persist(result, experimentId, window);

        } catch (Exception e) {
            long latency = System.currentTimeMillis() - start;
            int failures = consecutiveFailures.incrementAndGet();

            if (e instanceof java.util.concurrent.TimeoutException || e.getCause() instanceof java.util.concurrent.TimeoutException || e.getMessage() != null
                    && e.getMessage().contains("timeout")) {
                log.warn("ML service timeout after {}ms (failure {}/{})", latency, failures,
                        circuitBreakerFailureThreshold);
                if (failures >= circuitBreakerFailureThreshold) openCircuit();
                PredictionResult fallback = buildStaticFallback(window);
                fallback.setSource(PredictionResult.Source.FALLBACK_TIMEOUT);
                return persist(fallback, experimentId, window);
            } else {
                log.warn("ML service error: {} (failure {}/{})", e.getMessage(), failures,
                        circuitBreakerFailureThreshold);
                if (failures >= circuitBreakerFailureThreshold) openCircuit();
                return persist(buildStaticFallback(window), experimentId, window);
            }
        }
    }

    // ── Feature engineering ───────────────────────────────────────────────────

    /**
     * Build feature map from the last N telemetry records.
     * Features mirror exactly what the ML model was trained on.
     */
    private Map<String, Object> buildFeatures(List<TelemetryRecord> window) {
        Map<String, Object> f = new HashMap<>();

        // Utilization stats
        double[] utils = window.stream()
                .filter(r -> r.getBottleneckUtilization() != null)
                .mapToDouble(TelemetryRecord::getBottleneckUtilization).toArray();
        f.put("util_mean", mean(utils));
        f.put("util_std",  std(utils));
        f.put("util_max",  max(utils));

        // ICU delay stats
        double[] icuDelay = window.stream()
                .filter(r -> r.getIcuDelayMeanMs() != null)
                .mapToDouble(TelemetryRecord::getIcuDelayMeanMs).toArray();
        f.put("icu_delay_mean", mean(icuDelay));
        f.put("icu_delay_std",  std(icuDelay));
        f.put("icu_delay_p95",  window.stream()
                .filter(r -> r.getIcuDelayP95Ms() != null)
                .mapToDouble(TelemetryRecord::getIcuDelayP95Ms).average().orElse(0.0));

        // ICU jitter
        double[] jitter = window.stream()
                .filter(r -> r.getIcuJitterMs() != null)
                .mapToDouble(TelemetryRecord::getIcuJitterMs).toArray();
        f.put("icu_jitter_mean", mean(jitter));
        f.put("icu_jitter_std",  std(jitter));

        // ICU loss
        double[] loss = window.stream()
                .filter(r -> r.getIcuLossRate() != null)
                .mapToDouble(TelemetryRecord::getIcuLossRate).toArray();
        f.put("icu_loss_mean", mean(loss));
        f.put("icu_loss_max",  max(loss));

        // TCP throughput
        double[] labThroughput = window.stream()
                .filter(r -> r.getLabThroughputMbps() != null)
                .mapToDouble(TelemetryRecord::getLabThroughputMbps).toArray();
        f.put("lab_throughput_mean", mean(labThroughput));

        double[] guestThroughput = window.stream()
                .filter(r -> r.getGuestThroughputMbps() != null)
                .mapToDouble(TelemetryRecord::getGuestThroughputMbps).toArray();
        f.put("guest_throughput_mean", mean(guestThroughput));

        // Queue stats
        double[] qBacklog = window.stream()
                .filter(r -> r.getQueueBacklogBytes() != null)
                .mapToDouble(r -> r.getQueueBacklogBytes().doubleValue()).toArray();
        f.put("queue_backlog_mean", mean(qBacklog));
        f.put("queue_backlog_max",  max(qBacklog));

        f.put("window_size", window.size());
        return f;
    }

    /** Static rule-based fallback: utilization > threshold → predict congestion */
    private PredictionResult buildStaticFallback(List<TelemetryRecord> window) {
        double avgUtil = window.stream()
                .filter(r -> r.getBottleneckUtilization() != null)
                .mapToDouble(TelemetryRecord::getBottleneckUtilization)
                .average().orElse(0.0);
        double riskScore = avgUtil; // treat utilization directly as risk proxy
        boolean congested = avgUtil > fallbackUtilizationThreshold;
        return new PredictionResult(riskScore, congested,
                PredictionResult.Source.FALLBACK_STATIC, null, "fallback-threshold-v1");
    }

    // ── Circuit breaker ───────────────────────────────────────────────────────

    private boolean isCircuitOpen() {
        return System.currentTimeMillis() < circuitOpenUntil.get();
    }

    private void openCircuit() {
        long until = System.currentTimeMillis() + (circuitBreakerPauseSeconds * 1000L);
        circuitOpenUntil.set(until);
        log.error("ML circuit breaker OPENED — pausing ML calls for {}s", circuitBreakerPauseSeconds);
    }

    // ── Persistence ───────────────────────────────────────────────────────────

    private PredictionResult persist(PredictionResult result, Long experimentId, List<TelemetryRecord> window) {
        PredictionRecord record = PredictionRecord.builder()
                .experimentId(experimentId)
                .predictedAt(Instant.now())
                .congestionRisk(result.getCongestionRisk())
                .congestionPredicted(result.isCongestionPredicted())
                .modelVersion(result.getModelVersion())
                .predictionSource(mapSource(result.getSource()))
                .mlLatencyMs(result.getMlLatencyMs())
                .build();
        try {
            record.setInputFeaturesJson(new com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(buildFeatures(window)));
        } catch (com.fasterxml.jackson.core.JsonProcessingException ex) {
            log.warn("Could not serialize prediction input evidence", ex);
        }
        predictionRepository.save(record);
        return result;
    }

    private PredictionRecord.PredictionSource mapSource(PredictionResult.Source src) {
        return switch (src) {
            case ML_SERVICE      -> PredictionRecord.PredictionSource.ML_SERVICE;
            case FALLBACK_STATIC -> PredictionRecord.PredictionSource.FALLBACK_STATIC;
            case FALLBACK_TIMEOUT -> PredictionRecord.PredictionSource.FALLBACK_TIMEOUT;
            case FALLBACK_ERROR  -> PredictionRecord.PredictionSource.FALLBACK_ERROR;
        };
    }

    // ── Stat helpers ──────────────────────────────────────────────────────────

    private double mean(double[] arr) {
        if (arr.length == 0) return 0.0;
        double s = 0; for (double v : arr) s += v; return s / arr.length;
    }

    private double std(double[] arr) {
        if (arr.length < 2) return 0.0;
        double m = mean(arr);
        double v = 0; for (double x : arr) v += (x - m) * (x - m);
        return Math.sqrt(v / arr.length);
    }

    private double max(double[] arr) {
        OptionalDouble m = java.util.Arrays.stream(arr).max();
        return m.isPresent() ? m.getAsDouble() : 0.0;
    }
}
