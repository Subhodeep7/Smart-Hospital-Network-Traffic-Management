package com.hospitalnet.persistence;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

@Repository
public interface QosPolicyEventRepository extends JpaRepository<QosPolicyEvent, Long> {

    List<QosPolicyEvent> findByExperimentIdOrderByAppliedAtDesc(Long experimentId);

    Optional<QosPolicyEvent> findTopByExperimentIdOrderByAppliedAtDesc(Long experimentId);

    List<QosPolicyEvent> findTop10ByOrderByAppliedAtDesc();

    long countByExperimentId(Long experimentId);
}
