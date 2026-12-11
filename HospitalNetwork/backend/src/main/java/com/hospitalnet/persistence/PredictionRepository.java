package com.hospitalnet.persistence;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

@Repository
public interface PredictionRepository extends JpaRepository<PredictionRecord, Long> {

    List<PredictionRecord> findByExperimentIdOrderByPredictedAtDesc(Long experimentId);

    Optional<PredictionRecord> findTopByExperimentIdOrderByPredictedAtDesc(Long experimentId);

    List<PredictionRecord> findTop20ByExperimentIdOrderByPredictedAtDesc(Long experimentId);
}
