package com.hospitalnet.iot;

import org.springframework.data.jpa.repository.JpaRepository;
import java.util.Optional;

public interface IotRepository extends JpaRepository<IotReading, Long> {
    Optional<IotReading> findTopByExperimentIdAndDeviceIdOrderByReceivedAtDescIdDesc(Long experimentId, String deviceId);
}
