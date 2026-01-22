import os
from dotenv import load_dotenv
from google.cloud import resourcemanager_v3


# Load configuration
load_dotenv()


# Extract variables from .env
PROJECT_ID = os.getenv('PROJECT_ID')
DATASET_ID = os.getenv('BQ_DATASET_ID')
TABLE_ID = os.getenv('BQ_TABLE_ID')
OUTPUT_TOPIC_ID = os.getenv('ANOMALY_DETECTION_TOPIC_ID')
WINDOW_MINUTES  = os.getenv('ANOMALY_AGGREGATION_INTERVAL_MINUTES', '3')


rm_client = resourcemanager_v3.ProjectsClient()
project_name = f"projects/{PROJECT_ID}"
project = rm_client.get_project(name=project_name)
project_number = project.name.split("/")[1]

def generate_continuous_query_sql():
    # Construct full resource paths
    full_table_path = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"
    # Note: Pub/Sub URI requires the full project path format
    pubsub_uri = f"https://pubsub.googleapis.com/projects/{PROJECT_ID}/topics/{OUTPUT_TOPIC_ID}"
    
    # Define a name for the Continuous Query Job
    cq_job_name = "cq_anomaly_detector"

    sql = f"""
EXPORT DATA OPTIONS (
    format = 'CLOUD_PUBSUB',
    uri = '{pubsub_uri}'
) AS (


WITH network_metrics AS (
    SELECT
      _CHANGE_TIMESTAMP as bq_change_detection_ts,
      slice_id,
      slice_type,
      latency_ms,
      throughput_mbps,
      packet_loss_rate
    FROM
      APPENDS(TABLE `{full_table_path}`,
        -- Start processing data immediately (from now), looking back at the window buffer
        CURRENT_TIMESTAMP() - INTERVAL {int(WINDOW_MINUTES) + 5} MINUTE)
)

SELECT
    TO_JSON_STRING(
      STRUCT(
        anomaly_id,
        window_end,
        detection_time,
        slice_id,
        slice_type,
        avg_latency,
        avg_throughput,
        avg_packet_loss,
        anomaly_description
      )
    ) AS data,
    -- Optional: Add Pub/Sub attributes for routing/filtering
    slice_type AS _attributes_slice_type
  FROM (
    SELECT
        GENERATE_UUID() AS anomaly_id,
        window_end,
        slice_id,
        slice_type,
        CURRENT_TIMESTAMP() AS detection_time,
        ROUND(AVG(latency_ms), 2) AS avg_latency,
        ROUND(AVG(throughput_mbps), 2) AS avg_throughput,
        ROUND(AVG(packet_loss_rate), 4) AS avg_packet_loss,
        
        -- Anomaly Detection Logic
        CASE
            WHEN slice_type = 'URLLC' AND AVG(latency_ms) >= 60 THEN 'CRITICAL: Sustained High Latency'
            WHEN slice_type = 'eMBB'  AND AVG(throughput_mbps) <= 50 THEN 'WARNING: Sustained Low Throughput'
            WHEN slice_type = 'mMTC'  AND AVG(packet_loss_rate) >= 0.08 THEN 'WARNING: High Packet Loss'
            ELSE 'OK'
        END AS anomaly_description
    FROM
     tumble(TABLE network_metrics, 'bq_change_detection_ts', INTERVAL {int(WINDOW_MINUTES)} MINUTE)
    GROUP BY
        slice_id,
        slice_type,
        window_end
  )
  WHERE anomaly_description != 'OK'
);
    """

    print("-" * 20 + " GENERATED CONTINUOUS QUERY SQL " + "-" * 20)
    print(sql.strip())
    print("-" * 60)
    print("\n⚠️  IMPORTANT REQUIREMENTS:")
    print("1. **Edition:** This requires BigQuery Enterprise Edition (or higher) with explicit slot assignment.")
    print(f"2. **Permissions:** The BigQuery Service Account (service-{project_number}@gcp-sa-bigquery.iam.gserviceaccount.com)")
    print(f"   must have the 'Pub/Sub Publisher' role on the topic '{OUTPUT_TOPIC_ID}'.")

if __name__ == "__main__":
    generate_continuous_query_sql()