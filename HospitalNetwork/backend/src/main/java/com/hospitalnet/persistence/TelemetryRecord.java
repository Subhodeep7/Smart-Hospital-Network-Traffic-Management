package com.hospitalnet.persistence;

import jakarta.persistence.*;
import jakarta.validation.constraints.NotNull;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.Instant;

/**
 * Stores one telemetry window ingested from the network monitor script.
 * Each record corresponds to a 1-second aggregation window.
 */
@Entity
@Table(name = "telemetry_records", indexes = {
    @Index(name = "idx_telemetry_experiment_time", columnList = "experiment_id, window_start"),
    @Index(name = "idx_telemetry_window_start", columnList = "window_start")
})
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class TelemetryRecord {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @NotNull
    @Column(name = "experiment_id", nullable = false)
    private Long experimentId;

    /** Start of the 1-second aggregation window (epoch millis) */
    @NotNull
    @Column(name = "window_start", nullable = false)
    private Instant windowStart;

    // ─── ICU (UDP) metrics ───────────────────────────────────────────────────
    /** Mean one-way delay for ICU packets in this window (ms) */
    @Column(name = "icu_delay_mean_ms")
    private Double icuDelayMeanMs;

    /** 95th-percentile one-way delay for ICU packets (ms) */
    @Column(name = "icu_delay_p95_ms")
    private Double icuDelayP95Ms;

    /** Inter-packet jitter for ICU stream (ms) */
    @Column(name = "icu_jitter_ms")
    private Double icuJitterMs;

    /** ICU packet loss fraction [0.0 – 1.0] */
    @Column(name = "icu_loss_rate")
    private Double icuLossRate;

    /** Number of ICU packets received in this window */
    @Column(name = "icu_packets_received")
    private Integer icuPacketsReceived;

    /** Number of ICU packets expected (from seq numbers) */
    @Column(name = "icu_packets_expected")
    private Integer icuPacketsExpected;

    // ─── Lab (TCP) metrics ───────────────────────────────────────────────────
    /** Lab TCP throughput in this window (Mbps) */
    @Column(name = "lab_throughput_mbps")
    private Double labThroughputMbps;

    // ─── Guest (TCP) metrics ─────────────────────────────────────────────────
    /** Guest TCP throughput in this window (Mbps) */
    @Column(name = "guest_throughput_mbps")
    private Double guestThroughputMbps;

    // ─── Bottleneck / link metrics ───────────────────────────────────────────
    /** Estimated bottleneck utilization [0.0 – 1.0] */
    @Column(name = "bottleneck_utilization")
    private Double bottleneckUtilization;

    /** tc qdisc queue backlog in bytes */
    @Column(name = "queue_backlog_bytes")
    private Long queueBacklogBytes;

    /** tc qdisc queue backlog in packets */
    @Column(name = "queue_backlog_packets")
    private Integer queueBacklogPackets;

    /** Total bytes sent through the bottleneck qdisc this window */
    @Column(name = "qdisc_bytes_sent")
    private Long qdiscBytesSent;

    /** Total packets dropped by the bottleneck qdisc this window */
    @Column(name = "qdisc_drops")
    private Long qdiscDrops;

    /** Packets dropped due to policer/shaper overlimit */
    @Column(name = "qdisc_overlimits")
    private Long qdiscOverlimits;

    // ─── QoS state at time of measurement ───────────────────────────────────
    /** QoS policy active when this window was measured */
    @Column(name = "active_policy", length = 50)
    private String activePolicy;
}
