-- V1__create_schema.sql
-- Flyway migration: initial schema for Hospital QoS project

CREATE TABLE IF NOT EXISTS experiments (
    id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    qos_mode     VARCHAR(20)  NOT NULL,
    label        VARCHAR(100),
    traffic_seed BIGINT,
    started_at   DATETIME(6)  NOT NULL,
    ended_at     DATETIME(6),
    status       VARCHAR(20)  NOT NULL,
    notes        VARCHAR(500)
);

CREATE TABLE IF NOT EXISTS telemetry_records (
    id                    BIGINT AUTO_INCREMENT PRIMARY KEY,
    experiment_id         BIGINT       NOT NULL,
    window_start          DATETIME(6)  NOT NULL,
    icu_delay_mean_ms     DOUBLE,
    icu_delay_p95_ms      DOUBLE,
    icu_jitter_ms         DOUBLE,
    icu_loss_rate         DOUBLE,
    icu_packets_received  INT,
    icu_packets_expected  INT,
    lab_throughput_mbps   DOUBLE,
    guest_throughput_mbps DOUBLE,
    bottleneck_utilization DOUBLE,
    queue_backlog_bytes   BIGINT,
    queue_backlog_packets INT,
    qdisc_bytes_sent      BIGINT,
    qdisc_drops           BIGINT,
    qdisc_overlimits      BIGINT,
    active_policy         VARCHAR(50),
    INDEX idx_telemetry_experiment_time (experiment_id, window_start),
    INDEX idx_telemetry_window_start (window_start)
);

CREATE TABLE IF NOT EXISTS prediction_records (
    id                   BIGINT AUTO_INCREMENT PRIMARY KEY,
    experiment_id        BIGINT       NOT NULL,
    predicted_at         DATETIME(6)  NOT NULL,
    congestion_risk      DOUBLE       NOT NULL,
    congestion_predicted TINYINT(1),
    model_version        VARCHAR(50),
    prediction_source    VARCHAR(30),
    ml_latency_ms        BIGINT,
    INDEX idx_prediction_experiment_time (experiment_id, predicted_at)
);

CREATE TABLE IF NOT EXISTS qos_policy_events (
    id               BIGINT AUTO_INCREMENT PRIMARY KEY,
    experiment_id    BIGINT       NOT NULL,
    applied_at       DATETIME(6)  NOT NULL,
    previous_profile VARCHAR(50),
    new_profile      VARCHAR(50)  NOT NULL,
    trigger_reason   VARCHAR(100) NOT NULL,
    trigger_risk_score DOUBLE,
    interface_name   VARCHAR(20),
    success          TINYINT(1),
    error_message    VARCHAR(500),
    INDEX idx_qos_event_experiment_time (experiment_id, applied_at)
);
