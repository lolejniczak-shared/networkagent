import os
from dotenv import load_dotenv

# Load configuration
load_dotenv()

PROJECT_ID = os.getenv('GCP_PROJECT_ID')
DATASET_ID = os.getenv('BQ_DATASET_ID')
TABLE_ID = os.getenv('BQ_TABLE_ID')
WINDOW_MINUTES = os.getenv('ANOMALY_AGGREGATION_INTERVAL_MINUTES', '3')

def generate_and_print_query():
    full_table_id = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"
    
    # Construct the SQL Query
    query = f"""
    SELECT
        CURRENT_TIMESTAMP() AS detection_time,
        slice_id,
        slice_type,
        ROUND(AVG(latency_ms), 2) AS avg_latency,
        ROUND(AVG(throughput_mbps), 2) AS avg_throughput,
        ROUND(AVG(packet_loss_rate), 4) AS avg_packet_loss,
        COUNT(*) AS sample_count,
        CASE
            WHEN slice_type = 'URLLC' AND AVG(latency_ms) >= 60 THEN 'CRITICAL: Sustained High Latency'
            WHEN slice_type = 'eMBB'  AND AVG(throughput_mbps) <= 50 THEN 'WARNING: Sustained Low Throughput'
            WHEN slice_type = 'mMTC'  AND AVG(packet_loss_rate) >= 0.08 THEN 'WARNING: High Packet Loss'
            ELSE 'UNKNOWN'
        END AS anomaly_description
    FROM
        `{full_table_id}`
    WHERE
        timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {WINDOW_MINUTES} MINUTE)
    GROUP BY
        slice_id,
        slice_type
    HAVING
        (slice_type = 'URLLC' AND AVG(latency_ms) >= 60) OR
        (slice_type = 'eMBB' AND AVG(throughput_mbps) <= 50) OR
        (slice_type = 'mMTC' AND AVG(packet_loss_rate) >= 0.08)
    """

    print("-" * 20 + " GENERATED SQL QUERY " + "-" * 20)
    print(query)
    print("-" * 60)

if __name__ == "__main__":
    generate_and_print_query()