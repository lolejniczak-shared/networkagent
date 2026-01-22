CREATE TABLE anomalies (
    -- Identity
    anomaly_id STRING(36) NOT NULL,
    
    -- Network Context
    slice_id STRING(128) NOT NULL,
    slice_type STRING(50), -- e.g., URLLC, eMBB
    
    -- Anomaly Classification
    anomaly_type STRING(100), -- e.g., HIGH_LATENCY
    severity STRING(20),      -- e.g., CRITICAL, WARNING
    status STRING(20),        -- e.g., ACTIVE, MUTED, RESOLVED
    
    -- Data Snapshot (Crucial for Dashboard/History)
    description STRING(MAX),
    metrics_snapshot JSON,    -- Stores { "latency": 85.5, "throughput": 40.0, "packet_loss": 0.01 }
    
    -- Timing
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP,
    
    -- Agent & Automation Context
    last_agent_session_id STRING(128),
    agent_root_cause STRING(MAX), -- The natural language explanation from the Agent
    recommended_config JSON,      -- The specific JSON fix proposed by the Agent
    
    -- Audit
    created_at TIMESTAMP NOT NULL OPTIONS (allow_commit_timestamp=true),
    updated_at TIMESTAMP OPTIONS (allow_commit_timestamp=true)
) PRIMARY KEY (anomaly_id);