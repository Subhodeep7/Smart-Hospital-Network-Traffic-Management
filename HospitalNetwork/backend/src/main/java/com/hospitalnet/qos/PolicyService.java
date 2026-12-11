package com.hospitalnet.qos;

import com.hospitalnet.persistence.*;
import com.hospitalnet.persistence.QosPolicyEvent.QosProfile;
import com.hospitalnet.prediction.*;
import com.hospitalnet.telemetry.TelemetryService;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import java.time.Instant;
import java.util.List;

/** Only new, complete telemetry can drive a serialized transition. */
@Service
@RequiredArgsConstructor
public class PolicyService {
    private final TelemetryService telemetryService;
    private final PredictionClient predictionClient;
    private final TcQosAgent tcQosAgent;
    private final QosPolicyEventRepository policyEventRepository;
    @Value("${qos.interface:s1-eth4}") private String qosInterface;
    @Value("${qos.risk-threshold-high:0.70}") private double riskThresholdHigh;
    @Value("${qos.risk-threshold-low:0.30}") private double riskThresholdLow;
    @Value("${qos.high-risk-consecutive:3}") private int highRiskConsecutive;
    @Value("${qos.low-risk-consecutive:5}") private int lowRiskConsecutive;
    @Value("${qos.cooldown-dwell-seconds:30}") private long minimumDwellSeconds;
    public enum PolicyState { NORMAL, CONGESTION_RISK, COOLDOWN }
    private volatile PolicyState currentState = PolicyState.NORMAL;
    private volatile QosProfile currentProfile = QosProfile.BASELINE;
    private volatile String lastError = "";
    private long activeExperimentId = -1;
    private Experiment.QosMode mode = Experiment.QosMode.NONE;
    private int consecutiveHighRisk, consecutiveLowRisk;
    private Instant cooldownStartedAt, lastWindow;

    public PolicyState getCurrentState() { return currentState; }
    public QosProfile getCurrentProfile() { return currentProfile; }
    public String getLastError() { return lastError; }
    public boolean isActuatorEnabled() { return tcQosAgent.isEnabled(); }

    @Scheduled(fixedDelay = 1000)
    public synchronized void evaluate() {
        if (activeExperimentId < 0 || mode != Experiment.QosMode.ADAPTIVE || !tcQosAgent.isEnabled()) return;
        List<TelemetryRecord> window = telemetryService.getLatestForExperiment(activeExperimentId, 10);
        if (window.size() < 10) return;
        for (int i = 1; i < window.size(); i++) {
            if (window.get(i).getWindowStart() == null || window.get(i-1).getWindowStart() == null ||
                    java.time.Duration.between(window.get(i).getWindowStart(), window.get(i-1).getWindowStart()).getSeconds() != 1) {
                lastError = "Waiting for ten contiguous telemetry seconds";
                return;
            }
        }
        Instant newest = window.get(0).getWindowStart();
        if (newest == null || (lastWindow != null && !newest.isAfter(lastWindow))) return;
        if (newest.isBefore(Instant.now().minusSeconds(10))) {
            lastError = "Telemetry is stale; holding current profile";
            return;
        }
        lastWindow = newest;
        PredictionResult prediction = predictionClient.predict(window, activeExperimentId);
        if (prediction.getSource() != PredictionResult.Source.ML_SERVICE) {
            if (currentProfile != QosProfile.STATIC_HTB && !apply(QosProfile.STATIC_HTB, "ML_UNAVAILABLE_STATIC_FALLBACK", prediction.getCongestionRisk())) return;
            resetCounters();
            currentState = PolicyState.NORMAL;
            return;
        }
        double risk = prediction.getCongestionRisk();
        if (currentState == PolicyState.NORMAL) {
            consecutiveHighRisk = risk >= riskThresholdHigh ? consecutiveHighRisk + 1 : 0;
            if (consecutiveHighRisk >= highRiskConsecutive && apply(QosProfile.ADAPTIVE_PROTECT, "PREDICTED_CONGESTION", risk)) {
                currentState = PolicyState.CONGESTION_RISK;
                resetCounters();
            }
        } else if (currentState == PolicyState.CONGESTION_RISK) {
            consecutiveLowRisk = risk < riskThresholdLow ? consecutiveLowRisk + 1 : 0;
            if (consecutiveLowRisk >= lowRiskConsecutive) {
                currentState = PolicyState.COOLDOWN;
                cooldownStartedAt = Instant.now();
                consecutiveHighRisk = 0;
            }
        } else {
            consecutiveHighRisk = risk >= riskThresholdHigh ? consecutiveHighRisk + 1 : 0;
            if (consecutiveHighRisk >= highRiskConsecutive) {
                currentState = PolicyState.CONGESTION_RISK;
                resetCounters();
            } else if (risk < riskThresholdLow && cooldownStartedAt != null &&
                    !Instant.now().isBefore(cooldownStartedAt.plusSeconds(minimumDwellSeconds)) &&
                    apply(QosProfile.ADAPTIVE_RELAX, "COOLDOWN_EXPIRED", risk)) {
                currentState = PolicyState.NORMAL;
                resetCounters();
            }
        }
    }
    private boolean apply(QosProfile profile, String reason, Double risk) {
        if (!tcQosAgent.applyProfile(profile, qosInterface, activeExperimentId, currentProfile, reason, risk)) {
            lastError = "Traffic-control command failed; inspect the audit log.";
            return false;
        }
        currentProfile = profile;
        lastError = "";
        return true;
    }
    private void resetCounters() {
        consecutiveHighRisk = 0;
        consecutiveLowRisk = 0;
        cooldownStartedAt = null;
    }
    public synchronized void initializeForExperiment(Long id, Experiment.QosMode qosMode) {
        if (activeExperimentId >= 0) throw new IllegalStateException("A QoS experiment is already active");
        activeExperimentId = id;
        mode = qosMode;
        resetCounters();
        lastWindow = null;
        currentState = PolicyState.NORMAL;
        if (!tcQosAgent.isEnabled()) {
            if (qosMode != Experiment.QosMode.NONE) {
                activeExperimentId = -1;
                throw new IllegalStateException("Linux QoS is disabled. Use the network lab launcher.");
            }
            currentProfile = QosProfile.BASELINE;
            return;
        }
        QosProfile target = switch(qosMode) {
            case NONE -> QosProfile.BASELINE;
            case STATIC -> QosProfile.STATIC_HTB;
            case ADAPTIVE -> QosProfile.ADAPTIVE_RELAX;
        };
        if (!apply(target, "EXPERIMENT_START", null)) {
            activeExperimentId = -1;
            throw new IllegalStateException(lastError);
        }
    }
    public synchronized void teardownExperiment(Long id) {
        if (activeExperimentId != id) return;
        if (tcQosAgent.isEnabled() && !apply(QosProfile.BASELINE, "EXPERIMENT_STOP", null))
            throw new IllegalStateException(lastError);
        activeExperimentId = -1;
        currentState = PolicyState.NORMAL;
        resetCounters();
    }
}
