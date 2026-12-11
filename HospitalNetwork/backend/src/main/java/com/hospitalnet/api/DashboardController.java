package com.hospitalnet.api;

import com.hospitalnet.experiment.ExperimentService;
import com.hospitalnet.persistence.*;
import com.hospitalnet.qos.PolicyService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Controller;
import org.springframework.ui.Model;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;

import java.util.List;

/**
 * Serves the single-page Thymeleaf dashboard at GET /
 */
@Controller
@RequestMapping("/")
@RequiredArgsConstructor
public class DashboardController {

    private final ExperimentService experimentService;
    private final TelemetryRepository telemetryRepository;
    private final QosPolicyEventRepository policyEventRepository;
    private final PredictionRepository predictionRepository;
    private final PolicyService policyService;

    @GetMapping
    public String rescue() { return "rescue"; }

    @GetMapping("operations")
    public String operations() { return "operations"; }

    @GetMapping("guided")
    public String dashboard(Model model) {
        // Running experiment
        var running = experimentService.getRunning();
        model.addAttribute("runningExperiment", running);
        model.addAttribute("isRunning", running != null);

        // All experiments for selector
        model.addAttribute("experiments", experimentService.getAll());

        // Latest metrics (last 60 windows)
        List<TelemetryRecord> latest = telemetryRepository.findLatestN(60);
        model.addAttribute("latestMetrics", latest);

        // Latest single record for metric cards
        TelemetryRecord lastRecord = latest.isEmpty() ? null : latest.get(0);
        model.addAttribute("lastRecord", lastRecord);

        // Latest prediction
        if (running != null) {
            predictionRepository.findTopByExperimentIdOrderByPredictedAtDesc(running.getId())
                    .ifPresent(p -> model.addAttribute("latestPrediction", p));
        }

        // Current QoS state
        model.addAttribute("qosState",   policyService.getCurrentState().name());
        model.addAttribute("qosProfile", policyService.getCurrentProfile().name());

        // Last policy event
        policyEventRepository.findTop10ByOrderByAppliedAtDesc()
                .stream().findFirst()
                .ifPresent(e -> model.addAttribute("lastPolicyEvent", e));

        // QoS mode options for the dropdown
        model.addAttribute("qosModes", com.hospitalnet.persistence.Experiment.QosMode.values());

        return "dashboard";
    }
}
