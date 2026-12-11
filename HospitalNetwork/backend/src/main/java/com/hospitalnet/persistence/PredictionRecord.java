package com.hospitalnet.persistence;

import jakarta.persistence.*;
import jakarta.validation.constraints.NotNull;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.Instant;

/**
 * Stores one ML prediction result from the Python inference service.
 * Linked to the telemetry window that was used as input features.
 */
@Entity
@Table(name = "prediction_records", indexes = {
    @Index(name = "idx_prediction_experiment_time", columnList = "experiment_id, predicted_at")
})
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class PredictionRecord {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @NotNull
    @Column(name = "experiment_id", nullable = false)
    private Long experimentId;

    /** When this prediction was generated */
    @NotNull
    @Column(name = "predicted_at", nullable = false)
    private Instant predictedAt;

    /**
     * Predicted probability of congestion in the next 5-second window.
     * Range: [0.0, 1.0]
     */
    @NotNull
    @Column(name = "congestion_risk", nullable = false)
    private Double congestionRisk;

    /**
     * Binary prediction label: true = congestion predicted.
     * Derived from congestionRisk > threshold.
     */
    @Column(name = "congestion_predicted")
    private Boolean congestionPredicted;

    /** ML model version string (e.g. "v1", "rf-2024-01") */
    @Column(name = "model_version", length = 50)
    private String modelVersion;

    /**
     * Source of this prediction:
     * ML_SERVICE = from Python Flask service
     * FALLBACK_STATIC = ML unavailable, using static threshold
     * FALLBACK_TIMEOUT = ML timed out
     */
    @Enumerated(EnumType.STRING)
    @Column(name = "prediction_source", length = 30)
    private PredictionSource predictionSource;

    /** Round-trip time for the ML service HTTP call (ms) */
    @Column(name = "ml_latency_ms")
    private Long mlLatencyMs;

    @Lob
    @Column(name = "input_features_json")
    private String inputFeaturesJson;

    public enum PredictionSource {
        ML_SERVICE,
        FALLBACK_STATIC,
        FALLBACK_TIMEOUT,
        FALLBACK_ERROR
    }
}
