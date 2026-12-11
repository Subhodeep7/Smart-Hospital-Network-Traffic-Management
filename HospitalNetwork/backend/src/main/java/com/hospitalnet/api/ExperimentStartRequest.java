package com.hospitalnet.api;

import com.hospitalnet.persistence.Experiment;
import jakarta.validation.constraints.NotNull;
import lombok.Data;

/**
 * DTO for POST /api/experiments — start a new trial.
 */
@Data
public class ExperimentStartRequest {

    @NotNull(message = "qosMode is required (NONE, STATIC, or ADAPTIVE)")
    private Experiment.QosMode qosMode;

    /** Optional human-readable label for this trial */
    private String label;

    /** Random seed for reproducibility; server assigns one if omitted */
    private Long trafficSeed;

    /** Optional notes */
    private String notes;
}
