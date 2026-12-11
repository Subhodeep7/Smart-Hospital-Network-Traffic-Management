package com.hospitalnet.persistence;

import jakarta.persistence.*;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.Instant;

/**
 * Represents one experimental trial (a single run of the simulation
 * under a specific QoS mode and traffic seed).
 */
@Entity
@Table(name = "experiments")
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class Experiment {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /**
     * QoS mode for this trial.
     * NONE = no application-aware QoS (pfifo_fast default)
     * STATIC = HTB with fixed class rates
     * ADAPTIVE = AI-driven closed-loop control
     */
    @NotNull
    @Enumerated(EnumType.STRING)
    @Column(name = "qos_mode", nullable = false, length = 20)
    private QosMode qosMode;

    /** Human-readable label, e.g. "Baseline Trial 3" */
    @Column(name = "label", length = 100)
    private String label;

    /** Random seed used for traffic generators (for reproducibility) */
    @Column(name = "traffic_seed")
    private Long trafficSeed;

    /** When the experiment was started */
    @NotNull
    @Column(name = "started_at", nullable = false)
    private Instant startedAt;

    /** When the experiment ended (null while running) */
    @Column(name = "ended_at")
    private Instant endedAt;

    /** Current lifecycle state of the experiment */
    @NotNull
    @Enumerated(EnumType.STRING)
    @Column(name = "status", nullable = false, length = 20)
    private ExperimentStatus status;

    /** Notes or comments for this trial */
    @Column(name = "notes", length = 500)
    private String notes;

    public enum QosMode {
        NONE, STATIC, ADAPTIVE
    }

    public enum ExperimentStatus {
        RUNNING, COMPLETED, FAILED, STOPPED
    }
}
