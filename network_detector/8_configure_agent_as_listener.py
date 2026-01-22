import os
import time
from google.cloud import pubsub_v1
from google.cloud import storage
from googleapiclient.discovery import build
from dotenv import load_dotenv
from google.cloud import resourcemanager_v3
from google.pubsub_v1.types import JavaScriptUDF, MessageTransform


load_dotenv()

# --- CONFIGURATION ---
PROJECT_ID = os.getenv('PROJECT_ID')
REGION = os.getenv('REGION', 'us-central1')
BUCKET_NAME = os.getenv('STAGING_BUCKET').replace("gs://", "")
AGENT_URL = os.getenv('ADK_AGENT_ENGINE_RESOURCE_NAME')
SA_NAME = os.getenv('SERVICE_ACCOUNT_NAME', 'agent-automation-sa')

# Pipeline Resources
INPUT_TOPIC_ID = os.getenv('ANOMALY_DETECTION_TOPIC_ID', 'telco-slice-telemetry')
SUBSCRIPTION_ID = "push-anomalies-to-agent-sub"
JOB_NAME = "telco-anomaly-transform-job"
JS_FILENAME = "8a_transform.js"

def deploy_pipeline():
    print(f"🚀 Starting Pipeline Deployment for: {PROJECT_ID}")

    # 1. Get Topic
    publisher = pubsub_v1.PublisherClient()
    input_topic_path = publisher.topic_path(PROJECT_ID, INPUT_TOPIC_ID)


    url = (
            f"https://{REGION}-aiplatform.googleapis.com/v1/{AGENT_URL}:streamQuery"
        )


    # 4. Create Push Subscription (FIXED)
    print(f"🔗 Creating Push Subscription to {url}...")
    subscriber = pubsub_v1.SubscriberClient()
    subscription_path = subscriber.subscription_path(PROJECT_ID, SUBSCRIPTION_ID)

    rm_client = resourcemanager_v3.ProjectsClient()
    project_name = f"projects/{PROJECT_ID}"
    project = rm_client.get_project(name=project_name)
    project_number = project.name.split("/")[1]
    
    # Configure Authentication
    SA_EMAIL = f"{SA_NAME}@{PROJECT_ID}.iam.gserviceaccount.com"

    no_wrapper = pubsub_v1.types.PushConfig.NoWrapper(write_metadata=False)

    push_config = pubsub_v1.types.PushConfig(
        push_endpoint=url,
        oidc_token=pubsub_v1.types.PushConfig.OidcToken(
            service_account_email=SA_EMAIL
        ),
        no_wrapper=no_wrapper
    )
    
    code = ""
    with open(JS_FILENAME, "r", encoding="utf-8") as file:
            # .read() loads the entire file content into a single string
            code = file.read()

    udf = JavaScriptUDF(code=code, function_name="pubsub_to_adk_transform")
    transforms = [MessageTransform(javascript_udf=udf)]
    # Wrap subscriber in 'with' block as per official guidelines
    with subscriber:
        try:
            subscription = subscriber.create_subscription(
                request={
                    "name": subscription_path,
                    "topic": input_topic_path,
                    "push_config": push_config,
                    "message_transforms": transforms,
                    # CRITICAL: Agents take time to think. 
                    # Default is 10s, which will cause timeouts and duplicate invocations.
                    "ack_deadline_seconds": 120  
                }
            )
            print(f"✅ Push subscription created: {subscription.name}")
            print(f"   Endpoint: {AGENT_URL}")
            print(f"   Auth Service Account: {SA_EMAIL}")
            
        except Exception as e:
            if "AlreadyExists" in str(e):
                print(f"⚠️  Subscription already exists: {subscription_path}")
            else:
                print(f"❌ Error creating subscription: {e}")

if __name__ == "__main__":
    deploy_pipeline()