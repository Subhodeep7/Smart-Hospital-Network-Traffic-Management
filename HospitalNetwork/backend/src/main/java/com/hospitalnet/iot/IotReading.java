package com.hospitalnet.iot;

import jakarta.persistence.*;
import lombok.*;
import java.time.Instant;

@Entity
@Table(name = "iot_readings")
@Getter @Setter @NoArgsConstructor
public class IotReading {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    private Long experimentId;
    private String deviceId;
    private Long sequenceNumber;
    private Double sensorValue;
    private Instant sentAt;
    private Instant receivedAt;
    private Double networkDelayMs;
    private String sourceIp;
}
