package com.hospitalnet.persistence;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.time.Instant;
import java.util.List;
import java.util.Optional;

@Repository
public interface TelemetryRepository extends JpaRepository<TelemetryRecord, Long> {
    Optional<TelemetryRecord> findByExperimentIdAndWindowStart(Long experimentId, Instant windowStart);

    @Query("SELECT t FROM TelemetryRecord t WHERE t.experimentId = :expId AND t.bottleneckUtilization IS NOT NULL AND t.icuPacketsReceived IS NOT NULL ORDER BY t.windowStart DESC LIMIT :n")
    List<TelemetryRecord> findCompleteWindows(@Param("expId") Long expId, @Param("n") int n);

    List<TelemetryRecord> findByExperimentIdOrderByWindowStartAsc(Long experimentId);

    List<TelemetryRecord> findByExperimentIdAndWindowStartAfterOrderByWindowStartAsc(
            Long experimentId, Instant since);

    /** Most recent N records regardless of experiment */
    @Query("SELECT t FROM TelemetryRecord t ORDER BY t.windowStart DESC LIMIT :n")
    List<TelemetryRecord> findLatestN(@Param("n") int n);

    /** Most recent N records for a specific experiment */
    @Query("SELECT t FROM TelemetryRecord t WHERE t.experimentId = :expId ORDER BY t.windowStart DESC LIMIT :n")
    List<TelemetryRecord> findLatestNByExperiment(@Param("expId") Long expId, @Param("n") int n);

    /** Records in a time window for feature engineering */
    @Query("SELECT t FROM TelemetryRecord t WHERE t.experimentId = :expId " +
           "AND t.windowStart >= :from AND t.windowStart < :to " +
           "ORDER BY t.windowStart ASC")
    List<TelemetryRecord> findWindowForFeatures(
            @Param("expId") Long expId,
            @Param("from") Instant from,
            @Param("to") Instant to);

    /** Latest record for a given experiment */
    Optional<TelemetryRecord> findTopByExperimentIdOrderByWindowStartDesc(Long experimentId);
}
