package com.hospitalnet.persistence;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

@Repository
public interface ExperimentRepository extends JpaRepository<Experiment, Long> {

    List<Experiment> findAllByOrderByStartedAtDesc();

    List<Experiment> findByQosModeOrderByStartedAtDesc(Experiment.QosMode mode);

    Optional<Experiment> findTopByStatusOrderByStartedAtDesc(Experiment.ExperimentStatus status);

    List<Experiment> findByStatus(Experiment.ExperimentStatus status);
}
