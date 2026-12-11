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
 * Audit log of every QoS policy change applied to the bottleneck interface.
 * All changes go through the allowlisted tc agent and are recorded here.
 */
@Entity
@Table(name = "qos_policy_events", indexes = {
    @Index(name = "idx_qos_event_experiment_time", columnList = "experiment_id, applied_at")
})
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class QosPolicyEvent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @NotNull
    @Column(name = "experiment_id", nullable = false)
    private Long experimentId;

    /** When this policy change was applied */
    @NotNull
    @Column(name = "applied_at", nullable = false)
    private Instant appliedAt;

    /**
     * Previous policy profile.
     * Null if this is the first change in the experiment.
     */
    @Enumerated(EnumType.STRING)
    @Column(name = "previous_profile", length = 50)
    private QosProfile previousProfile;

    /** New policy profile that was applied */
    @NotNull
    @Enumerated(EnumType.STRING)
    @Column(name = "new_profile", nullable = false, length = 50)
    private QosProfile newProfile;

    /**
     * Reason/trigger for the change:
     * ADAPTIVE_HIGH_RISK, ADAPTIVE_LOW_RISK, MANUAL, EXPERIMENT_START,
     * EXPERIMENT_STOP, ML_FALLBACK, COOLDOWN_EXPIRED
     */
    @NotBlank
    @Column(name = "trigger_reason", nullable = false, length = 100)
    private String triggerReason;

    /** Congestion risk score that triggered this change (if adaptive) */
    @Column(name = "trigger_risk_score")
    private Double triggerRiskScore;

    /** Name of the network interface this policy was applied to */
    @Column(name = "interface_name", length = 20)
    private String interfaceName;

    /** Whether the tc command executed successfully */
    @Column(name = "success")
    private Boolean success;

    /** Error message if application failed */
    @Column(name = "error_message", length = 500)
    private String errorMessage;

    public enum QosProfile {
        /** Default Linux pfifo_fast — no application-aware QoS */
        BASELINE,
        /** HTB with fixed guaranteed rates for ICU/LAB/GUEST */
        STATIC_HTB,
        /**
         * HTB in protection mode: ICU ceiling raised, GUEST ceiling
         * clamped — activated when high congestion risk is predicted.
         */
        ADAPTIVE_PROTECT,
        /**
         * HTB relaxed mode: rates returned to nominal after
         * congestion risk drops and cooldown elapses.
         */
        ADAPTIVE_RELAX
    }
}
