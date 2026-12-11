CREATE TABLE iot_readings (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    experiment_id BIGINT NOT NULL,
    device_id VARCHAR(255) NOT NULL,
    sequence_number BIGINT NOT NULL,
    sensor_value DOUBLE NOT NULL,
    sent_at DATETIME(6) NOT NULL,
    received_at DATETIME(6) NOT NULL,
    network_delay_ms DOUBLE NOT NULL,
    source_ip VARCHAR(255) NOT NULL,
    INDEX idx_iot_device_time (experiment_id, device_id, received_at),
    FOREIGN KEY (experiment_id) REFERENCES experiments(id)
);
