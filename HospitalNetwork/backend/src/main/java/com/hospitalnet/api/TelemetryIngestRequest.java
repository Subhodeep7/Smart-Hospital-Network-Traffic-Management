package com.hospitalnet.api;

import com.fasterxml.jackson.annotation.JsonFormat;
import jakarta.validation.constraints.*;
import lombok.Data;

import java.time.Instant;

/**
 * Inbound DTO for POST /api/telemetry.
 * Sent by the network monitor script every second.
 */
@Data
public class TelemetryIngestRequest {

    @NotNull(message = "experimentId is required")
    private Long experimentId;

    /** ISO-8601 timestamp for the start of this 1-second window */
    @NotNull(message = "windowStart is required")
    private Instant windowStart;

    // ─── ICU metrics ─────────────────────────────────────────────────────────
    @DecimalMin(value = "0.0") private Double icuDelayMeanMs;
    @DecimalMin(value = "0.0") private Double icuDelayP95Ms;
    @DecimalMin(value = "0.0") private Double icuJitterMs;

    @DecimalMin(value = "0.0")
    @DecimalMax(value = "1.0")
    private Double icuLossRate;

    @Min(0) private Integer icuPacketsReceived;
    @Min(0) private Integer icuPacketsExpected;

    // ─── Lab metrics ──────────────────────────────────────────────────────────
    @DecimalMin(value = "0.0") private Double labThroughputMbps;

    // ─── Guest metrics ────────────────────────────────────────────────────────
    @DecimalMin(value = "0.0") private Double guestThroughputMbps;

    // ─── Bottleneck metrics ───────────────────────────────────────────────────
    @DecimalMin(value = "0.0")
    @DecimalMax(value = "1.0")
    private Double bottleneckUtilization;

    @Min(0) private Long queueBacklogBytes;
    @Min(0) private Integer queueBacklogPackets;
    @Min(0) private Long qdiscBytesSent;
    @Min(0) private Long qdiscDrops;
    @Min(0) private Long qdiscOverlimits;

    /** Active QoS policy when this window was captured */
    private String activePolicy;
}
