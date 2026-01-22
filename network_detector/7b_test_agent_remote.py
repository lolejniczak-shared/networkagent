import vertexai
import os
from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.tools import google_search  # Import the tool
from vertexai import agent_engines
import asyncio 

load_dotenv()

PROJECT_ID=os.getenv('GOOGLE_CLOUD_PROJECT')
LOCATION = os.getenv('GOOGLE_CLOUD_LOCATION')
AGENT_ENGINE_URI=os.getenv("ADK_AGENT_ENGINE_RESOURCE_NAME")

app = vertexai.agent_engines.get(AGENT_ENGINE_URI)
print(app)

async def main():
    user_id = "u_456"
    
    async for event in app.async_stream_query(
        user_id=user_id,
        message="""
        SYSTEM ALERT: Network Anomaly Detected
        --------------------------------------
        ANOMALY ID: a1b2-c3d4-urllc-00199
        SLICE ID: slice-factory-automation-05 (URLLC)
        ISSUE: CRITICAL: Latency SLA Breach ( > 50ms)
        DETECTION_TIME: 2024-03-14T08:45:00Z
        METRICS:
        - Latency: 85.4ms
        - Throughput: 12.5Mbps
        - Packet Loss: 0.001
        --------------------------------------
        TASK: Analyze this metric deviation and recommend a configuration fix JSON.
        """,
    ):
        print(event)   

# 4. Run the main async function
if __name__ == "__main__":
    asyncio.run(main())