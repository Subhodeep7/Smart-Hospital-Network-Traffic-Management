package com.hospitalnet.prediction;
import com.hospitalnet.persistence.*;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController @RequiredArgsConstructor
@RequestMapping("/api/predictions")
public class PredictionController {
    private final PredictionRepository repository;
    @GetMapping("/{experimentId}")
    public List<PredictionRecord> latest(@PathVariable Long experimentId) {
        return repository.findByExperimentIdOrderByPredictedAtDesc(experimentId);
    }
}
