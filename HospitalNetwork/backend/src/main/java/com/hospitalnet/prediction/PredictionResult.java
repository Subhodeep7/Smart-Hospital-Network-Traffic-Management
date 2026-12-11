package com.hospitalnet.prediction;

import lombok.AllArgsConstructor;
import lombok.Data;

/**
 * Result from the ML prediction service (or a fallback when unavailable).
 */
@Data
@AllArgsConstructor
public class PredictionResult {

    /** Predicted congestion probability [0.0, 1.0] */
    private double congestionRisk;

    /** Binary prediction derived from risk > threshold */
    private boolean congestionPredicted;

    /** Where the prediction came from */
    private Source source;

    /** ML service round-trip time (ms), null for fallbacks */
    private Long mlLatencyMs;

    /** Model version string */
    private String modelVersion;

    public enum Source {
        ML_SERVICE,
        FALLBACK_STATIC,   // rule-based threshold when ML is down
        FALLBACK_TIMEOUT,  // ML call timed out
        FALLBACK_ERROR     // ML call threw exception
    }

    /** Convenience factory for static fallback */
    public static PredictionResult staticFallback(double riskScore) {
        return new PredictionResult(riskScore, riskScore >= 0.70, Source.FALLBACK_STATIC, null, "fallback-v1");
    }

    public static PredictionResult timeout() {
        return new PredictionResult(0.0, false, Source.FALLBACK_TIMEOUT, null, "fallback-v1");
    }

    public static PredictionResult error() {
        return new PredictionResult(0.0, false, Source.FALLBACK_ERROR, null, "fallback-v1");
    }
}
