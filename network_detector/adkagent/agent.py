import os
from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.agents import LlmAgent, BaseAgent, LoopAgent, SequentialAgent
from google.genai import types
from google.adk.apps import App
from google.adk.plugins.bigquery_agent_analytics_plugin import BigQueryAgentAnalyticsPlugin
from pydantic import BaseModel, Field
from typing import Optional
import json
import datetime
from google.adk.agents.callback_context import CallbackContext
from typing import Dict, Any, Literal

load_dotenv()
PROJECT_ID = os.getenv('GOOGLE_CLOUD_PROJECT')
REGION= os.getenv('GOOGLE_CLOUD_LOCATION')
BQ_DATASET = os.getenv('BQ_DATASET_ID')
BQ_TABLE = os.getenv('BQ_TABLE_ID')

MODEL = "gemini-2.5-flash"
AGENT_APP_NAME = 'network_anomaly_expert'


class AnomalyDefinition(BaseModel):
    """
    Structured representation of a Telco Network Anomaly.
    Matches the data exported from BigQuery Continuous Queries.
    """
    anomaly_id: str = Field(
        description="The unique identifier of the anomaly - uuid."
    )
    slice_id: str = Field(
        description="The unique identifier of the network slice (e.g., slice-urllc-001)."
    )
    slice_type: str = Field(
        "General", 
        description="The category of the slice (e.g., URLLC, eMBB, mMTC)."
    )
    anomaly_description: str = Field(
        description="Description of the detected issue (e.g., 'Sustained High Latency')."
    )
    avg_latency: float = Field(
        0.0, 
        description="Average latency in ms at the time of detection."
    )
    avg_throughput: float = Field(
        0.0, 
        description="Average throughput in Mbps at the time of detection."
    )
    avg_packet_loss: float = Field(
        0.0, 
        description="Packet loss rate (0.0 to 1.0)."
    )
    detection_time: str = Field(
        description="Timestamp when the anomaly was detected (ISO 8601 string)."
    )


class ConfigurationDefinition(BaseModel):
    """
    Structured output for the Agent's recommended network remediation.
    This structure is saved to Spanner and sent to the orchestration layer.
    """
    
    target_slice_id: str = Field(
        description="The unique identifier of the slice to be reconfigured (e.g., 'slice-urllc-001')."
    )
    
    remediation_action: Literal["scale_compute", "reroute_traffic", "adjust_qos", "restart_service"] = Field(
        description="The specific corrective action to perform."
    )
    
    parameters: Dict[str, Any] = Field(
        description="Key-value pairs defining the technical specs of the change. "
                    "Example: {'cpu_limit': '4000m', 'replica_count': 5, 'priority': 'high'}."
    )
    
    justification: str = Field(
        description="The Agent's reasoning for choosing this specific configuration. "
                    "This helps the human operator decide whether to approve the fix."
    )
    
    risk_level: Literal["Low", "Medium", "High"] = Field(
        "Low", 
        description="Assessment of potential service disruption during this update."
    )


data_collection_agent = Agent(
        model=MODEL,
        name="data_collection_agent",
        instruction="""You are networking experts and your task is to review messages including details about detected anomalies. 
        Your goal is to review it and synthesize key information for downstream analysis""",
        output_schema = AnomalyDefinition,
        output_key = "anomaly_definition"
)


configuration_design_agent = Agent(
        model=MODEL,
        name="configuration_design_agent",
        instruction="""You are networking experts and your task is to design new configuration for slice taking after reviewing detected anomaly signals""",
        output_schema = ConfigurationDefinition,
        output_key = "configuration_definition"
)

root_agent = SequentialAgent(
    name = "review_workflow",
    sub_agents = [data_collection_agent, configuration_design_agent, agent2]
)





"""A plugin that logs agent analytic events to Google BigQuery."""
bq_logging_plugin = BigQueryAgentAnalyticsPlugin(
    project_id=PROJECT_ID, # project_id is required input from user
    location = REGION,
    dataset_id=BQ_DATASET, # dataset_id is required input from user
    table_id=BQ_TABLE # Optional: defaults to "agent_events". The plugin automatically creates this table if it doesn't exist.
)


app = App(
    name="adkagent",
    root_agent=root_agent,
    plugins=[bq_logging_plugin],
)