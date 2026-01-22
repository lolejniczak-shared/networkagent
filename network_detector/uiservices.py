import os
import json
import random
import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

# --- GOOGLE CLOUD IMPORTS ---
from google.cloud import spanner
from google.cloud import pubsub_v1
from google.cloud import bigquery

# --- CONFIGURATION ---
SPANNER_INSTANCE_ID = os.getenv("SPANNER_INSTANCE", "telco-spanner-instance")
SPANNER_DATABASE_ID = os.getenv("SPANNER_DATABASE", "telco-network-db")
PROJECT_ID = os.getenv('PROJECT_ID')
BQ_DATASET = os.getenv('BQ_DATASET_ID')
BIGQUERY_LOGS_TABLE_NAME = os.getenv("BIGQUERY_LOGS_TABLE", "adkagent_events")
BIGQUERY_METRICS_TABLE_NAME=os.getenv("BQ_TABLE_ID", "adkagent_events")

BIGQUERY_LOGS_TABLE=f"{PROJECT_ID}.{BQ_DATASET}.{BIGQUERY_LOGS_TABLE_NAME}"
BIGQUERY_METRICS_TABLE=f"{PROJECT_ID}.{BQ_DATASET}.{BIGQUERY_METRICS_TABLE_NAME}"
CONFIGURATION_TOPIC_ID = os.getenv("CONFIGURATION_TOPIC_ID", "configurations-telco-slice-telemetry")

# --- CLIENT INITIALIZATION ---
try:
    spanner_client = spanner.Client(project=PROJECT_ID)
    spanner_instance = spanner_client.instance(SPANNER_INSTANCE_ID)
    spanner_database = spanner_instance.database(SPANNER_DATABASE_ID)
    
    publisher_client = pubsub_v1.PublisherClient()
    config_topic_path = publisher_client.topic_path(PROJECT_ID, CONFIGURATION_TOPIC_ID)
    
    bq_client = bigquery.Client(project=PROJECT_ID)
    print("✅ GCP Clients Initialized Successfully")
except Exception as e:
    print(f"⚠️ Warning: Could not initialize GCP clients. Error: {e}")
    spanner_database = None
    publisher_client = None
    bq_client = None

# --- DATA CLASSES (Standard Python) ---
@dataclass
class AnomalyData:
    id: str
    slice_id: str
    type: str
    severity: str
    status: str
    start_time: str
    description: str
    recommended_config: str
    metrics_snapshot: str
    agent_root_cause: str
    last_agent_session_id: str

@dataclass
class MetricPointData:
    time: str
    value: float

@dataclass
class LogData:
    timestamp: str
    event_type: str
    agent: str
    summary: str
    raw_content: str
    status: str
    latency_ms: str


# --- DATA ACCESS FUNCTIONS ---

def fetch_anomalies_list(active_only: bool) -> List[AnomalyData]:
    """Queries Cloud Spanner for anomalies."""
    if not spanner_database: return []
    
    results = []
    try:
        with spanner_database.snapshot() as snapshot:
            query = """
                SELECT 
                    anomaly_id, slice_id, slice_type, anomaly_type, 
                    severity, status, start_time, description, 
                    metrics_snapshot, recommended_config, agent_root_cause,
                    last_agent_session_id 
                FROM anomalies
            """
            if active_only:
                query += " WHERE status = 'ACTIVE'"
            
            query += " ORDER BY start_time DESC LIMIT 20"
            
            rows = snapshot.execute_sql(query)
            
            for row in rows:
                # Safe JSON serialization
                metrics_json = row[8] if row[8] else "{}"
                if isinstance(metrics_json, dict): metrics_json = json.dumps(metrics_json)
                
                config_json = row[9] if row[9] else "{}"
                if isinstance(config_json, dict): config_json = json.dumps(config_json)

                results.append(AnomalyData(
                    id=row[0],
                    slice_id=row[1],
                    type=f"{row[2]} - {row[3]}",
                    severity=row[4],
                    status=row[5],
                    start_time=row[6].isoformat() if row[6] else datetime.datetime.now().isoformat(),
                    description=row[7],
                    metrics_snapshot=metrics_json,
                    recommended_config=config_json,
                    agent_root_cause=row[10] or "Analysis pending...",
                    last_agent_session_id=row[11] or ""
                ))
    except Exception as e:
        print(f"❌ Error fetching from Spanner: {e}")
        return []

    return results


def get_metrics_for_anomaly(slice_id: str, start_time_str: str) -> Dict[str, List[MetricPointData]]:
    """
    Queries the BigQuery table 'slice_performance_metrics' for real historical data
    around the anomaly's start time.
    """
    metrics = {
        "latency": [],
        "throughput": [],
        "packet_loss": []
    }
    
    if not bq_client or not slice_id: 
        return metrics

    # 1. Define Time Window (UTC Aware)
    utc_now = datetime.datetime.now(datetime.timezone.utc)
    
    # Parse Start Time
    if start_time_str:
        try:
            start_dt = datetime.datetime.fromisoformat(start_time_str)
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=datetime.timezone.utc)
        except:
            start_dt = utc_now
    else:
        start_dt = utc_now

    # Window: 30 mins before -> 90 mins after (or until now)
    window_start = start_dt - datetime.timedelta(minutes=30)
    window_end = start_dt + datetime.timedelta(minutes=90)
    
    if window_end > utc_now:
        window_end = utc_now

    # 2. BigQuery SQL
    # Matches schema from image_14e243.png
    query = f"""
        SELECT 
            timestamp, 
            latency_ms, 
            throughput_mbps, 
            packet_loss_rate
        FROM `{BIGQUERY_METRICS_TABLE}`
        WHERE slice_id = @slice_id
          AND timestamp BETWEEN @start_ts AND @end_ts
        ORDER BY timestamp ASC
        LIMIT 1000
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("slice_id", "STRING", slice_id),
            bigquery.ScalarQueryParameter("start_ts", "TIMESTAMP", window_start),
            bigquery.ScalarQueryParameter("end_ts", "TIMESTAMP", window_end)
        ]
    )

    try:
        results = bq_client.query(query, job_config=job_config).result()
        
        for row in results:
            t_str = row.timestamp.isoformat()
            
            # Latency (nullable float)
            if row.latency_ms is not None:
                metrics["latency"].append(MetricPointData(time=t_str, value=float(row.latency_ms)))
            
            # Throughput (nullable float)
            if row.throughput_mbps is not None:
                metrics["throughput"].append(MetricPointData(time=t_str, value=float(row.throughput_mbps)))
                
            # Packet Loss (nullable float)
            if row.packet_loss_rate is not None:
                metrics["packet_loss"].append(MetricPointData(time=t_str, value=float(row.packet_loss_rate)))

    except Exception as e:
        print(f"❌ BigQuery Metrics Error: {e}")
        # Return empty metrics on error so chart shows 'No data' instead of crashing
        
    return metrics


def get_logs_for_session(session_id: str) -> List[LogData]:
    """
    Queries BigQuery logs for a specific session ID using the schema from user images.
    """
    if not bq_client or not session_id: return []

    logs = []
    # Query matches the schema in image_13f2be.png
    query = f"""
        SELECT 
            timestamp, 
            event_type, 
            agent, 
            content, 
            status, 
            error_message,
            latency_ms
        FROM `{BIGQUERY_LOGS_TABLE}`
        WHERE session_id = @session_id
        ORDER BY timestamp ASC 
        LIMIT 100
    """
    
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("session_id", "STRING", session_id)]
    )

    try:
        results = bq_client.query(query, job_config=job_config).result()
        for row in results:
            ts_str = row.timestamp.isoformat() if row.timestamp else ""
            evt = row.event_type
            agent_name = row.agent or "System"
            status = row.status or "OK"
            
            # Helper to get latency if exists
            lat = ""
            if row.latency_ms:
                # latency_ms is JSON, might be int or dict depending on driver
                lat = str(row.latency_ms) + "ms"

            # --- CONTENT PARSING LOGIC ---
            # Content is JSON type. It might come as a dict or a JSON string.
            raw_content_val = row.content
            content_dict = {}
            summary = ""

            # Normalize content to dict
            if isinstance(raw_content_val, str):
                try:
                    content_dict = json.loads(raw_content_val)
                except:
                    # If it's just a string message (like in row 3 of image_132372.png)
                    summary = raw_content_val
            elif isinstance(raw_content_val, dict):
                content_dict = raw_content_val
            
            # If we haven't set summary from a raw string, extract it from JSON
            if not summary:
                if evt == "USER_MESSAGE_RECEIVED":
                    # Based on row 1 in image_132372.png
                    summary = f"User Input: {content_dict.get('text_summary', 'No text')}"
                
                elif evt == "LLM_RESPONSE":
                    # Based on row 5 in image_132372.png
                    resp_obj = content_dict.get('response', {})
                    text = resp_obj.get('text', '') if isinstance(resp_obj, dict) else str(resp_obj)
                    summary = f"🗣️ Answer: {text[:200]}..." if text else "LLM Response (Empty)"

                elif evt == "LLM_REQUEST":
                     # Based on row 4 in image_132372.png
                    prompts = content_dict.get('prompt', [])
                    if isinstance(prompts, list) and len(prompts) > 0:
                        last_msg = prompts[-1].get('content', '')
                        summary = f"🤔 Asking Model: {last_msg[:100]}..."
                    else:
                        summary = "Sending Request to LLM..."

                elif evt == "TOOL_CALL":
                     summary = f"🛠️ Using Tool: {content_dict.get('tool_name', 'Unknown')}"

                elif evt == "ERROR" or status == "ERROR":
                    err_msg = row.error_message or content_dict.get('error_message', 'Unknown Error')
                    summary = f"❌ Error: {err_msg}"

                elif evt == "AGENT_STARTING":
                    summary = "🚀 Agent Session Started"
                
                elif evt == "AGENT_COMPLETED":
                    summary = "✅ Analysis Complete"
                
                else:
                    # Fallback
                    summary = str(content_dict)[:100]

            logs.append(LogData(
                timestamp=ts_str,
                event_type=evt or "UNKNOWN",
                agent=agent_name,
                summary=summary,
                raw_content=str(raw_content_val),
                status=status,
                latency_ms=lat
            ))

    except Exception as e:
        print(f"❌ BigQuery Error: {e}")
        logs.append(LogData(
            timestamp=datetime.datetime.now().isoformat(), 
            event_type="ERROR", 
            agent="System", 
            summary=f"Failed to query BigQuery: {e}", 
            raw_content="",
            status="ERROR",
            latency_ms=""
        ))
        
    return logs


def publish_configuration(config_json: str) -> bool:
    """Publishes config to Pub/Sub."""
    if not publisher_client: return False
    try:
        future = publisher_client.publish(config_topic_path, config_json.encode("utf-8"))
        print(f"🚀 Published Config: {future.result()}")
        return True
    except Exception as e:
        print(f"❌ Pub/Sub Error: {e}")
        return False


def set_anomaly_status(anomaly_id: str, new_status: str):
    """Updates status in Spanner."""
    if not spanner_database: return
    try:
        def update_txn(transaction):
            transaction.update(
                table="anomalies",
                columns=["anomaly_id", "status", "updated_at"],
                values=[[anomaly_id, new_status, spanner.COMMIT_TIMESTAMP]]
            )
        spanner_database.run_in_transaction(update_txn)
        print(f"✅ Status updated: {anomaly_id} -> {new_status}")
    except Exception as e:
        print(f"❌ Spanner Update Error: {e}")