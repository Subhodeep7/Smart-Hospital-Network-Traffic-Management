package com.hospitalnet.qos;

import com.hospitalnet.persistence.QosPolicyEvent;
import com.hospitalnet.persistence.QosPolicyEventRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.Instant;
import java.util.List;
import java.util.Map;

/**
 * REST endpoint exposing current QoS state and audit log.
 *
 * GET /api/qos/current  – current state, profile, last event
 * GET /api/qos/events   – last 10 policy change events
 */
@RestController
@RequestMapping("/api/qos")
@RequiredArgsConstructor
public class QosController {

    private final PolicyService policyService;
    private final QosPolicyEventRepository policyEventRepository;

    @GetMapping("/current")
    public Map<String, Object> getCurrent() {
        QosPolicyEvent lastEvent = policyEventRepository
                .findTop10ByOrderByAppliedAtDesc()
                .stream().findFirst().orElse(null);

        return Map.of(
                "state",       policyService.getCurrentState().name(),
                "profile",     policyService.getCurrentProfile().name(),
                "actuatorEnabled", policyService.isActuatorEnabled(),
                "lastError", policyService.getLastError(),
                "timestamp",   Instant.now().toString(),
                "lastEvent",   lastEvent != null ? Map.of(
                        "appliedAt",    lastEvent.getAppliedAt().toString(),
                        "newProfile",   lastEvent.getNewProfile().name(),
                        "triggerReason", lastEvent.getTriggerReason(),
                        "success",      lastEvent.getSuccess()
                ) : Map.of()
        );
    }

    @GetMapping("/events")
    public List<QosPolicyEvent> getRecentEvents() {
        return policyEventRepository.findTop10ByOrderByAppliedAtDesc();
    }
}
