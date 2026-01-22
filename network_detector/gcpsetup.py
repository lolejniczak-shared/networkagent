import os
from google.cloud import pubsub_v1
from google.cloud import bigquery
from google.api_core.exceptions import AlreadyExists, Conflict
from dotenv import load_dotenv
import subprocess
import time
# Retrieve project number to construct the service agent email
from google.cloud import resourcemanager_v3

# Load environment variables
load_dotenv()


PROJECT_ID = os.getenv('PROJECT_ID')
REGION = os.getenv("REGION")
INPUT_TOPIC_ID = os.getenv('INGESTION_PUBSUB_TOPIC_ID')
ANOMALIES_TOPIC_ID = os.getenv('ANOMALY_DETECTION_TOPIC_ID')
CONFIGURATIONS_TOPIC_ID = os.getenv('CONFIGURATION_TOPIC_ID')
SUB_ID = os.getenv('INGESTION_PUBSUB_SUBSCRIPTION_ID')
BQ_DATASET = os.getenv('BQ_DATASET_ID')
BQ_TABLE = os.getenv('BQ_TABLE_ID')
SA_NAME = os.getenv('SERVICE_ACCOUNT_NAME', 'agent-automation-sa')

rm_client = resourcemanager_v3.ProjectsClient()
project_name = f"projects/{PROJECT_ID}"
project = rm_client.get_project(name=project_name)
project_number = project.name.split("/")[1]

SA_EMAIL = f"{SA_NAME}@{PROJECT_ID}.iam.gserviceaccount.com"

def run_cmd(cmd):
    """Helper to run shell commands."""
    try:
        subprocess.run(cmd, check=True, shell=False, stdout=subprocess.DEVNULL)
    except subprocess.CalledProcessError as e:
        print(f"   ❌ Command failed: {' '.join(cmd)}")
        raise e

def setup_service_account():
    print(f"🔐 Setting up Service Account: {SA_EMAIL}...")

    # 1. Create Service Account (if not exists)
    try:
        run_cmd([
            "gcloud", "iam", "service-accounts", "create", SA_NAME,
            "--display-name", "Automation SA for Telco Agent",
            "--project", PROJECT_ID
        ])
        print(f"   ✅ Created Service Account: {SA_NAME}")
    except Exception:
        print(f"   ⚠️  Service Account '{SA_NAME}' likely already exists.")

    # 2. Grant Permissions to the Service Account
    # It needs to invoke Agent Engine and use Vertex AI and read continuous query job ... meaning it needs access to table from which continuous query will read
    roles = ["roles/run.invoker", "roles/aiplatform.user", "roles/pubsub.viewer", "roles/pubsub.publisher", "roles/pubsub.subscriber", "roles/bigquery.jobUser", "roles/bigquery.dataEditor"]
    for role in roles:
        run_cmd([
            "gcloud", "projects", "add-iam-policy-binding", PROJECT_ID,
            f"--member=serviceAccount:{SA_EMAIL}",
            f"--role={role}",
            "--condition=None"
        ])
    print(f"   ✅ Granted roles {roles} to {SA_EMAIL}")

    # 3. Allow Pub/Sub to impersonate this Service Account (Token Creator)
    # This is CRITICAL. The Google-managed Pub/Sub agent needs permission to 
    # sign OIDC tokens AS your new Service Account.
    
    # Get Project Number
    project_number = subprocess.check_output(
        f"gcloud projects describe {PROJECT_ID} --format='value(projectNumber)'", 
        shell=True
    ).decode().strip()
    
    pubsub_sa = f"service-{project_number}@gcp-sa-pubsub.iam.gserviceaccount.com"
    
    run_cmd([
        "gcloud", "iam", "service-accounts", "add-iam-policy-binding", SA_EMAIL,
        f"--member=serviceAccount:{pubsub_sa}",
        "--role=roles/iam.serviceAccountTokenCreator",
        "--project", PROJECT_ID,
        "--condition=None"
    ])
    print(f"   ✅ Authorized Google Pub/Sub Agent ({pubsub_sa}) to use this SA.")



    print("\n[3] FOR DATA TO FLOW FROM PUBSUB TO BIGQUERY (CRITICAL):")
    print("    Google's managed Pub/Sub Service Account needs access to your BigQuery table.")
    print("    Please run the following command in your terminal if subscription creation failed or data isn't showing up:")

# --- 3. Configure Google's Pub/Sub Service Agent ---
    # Get Project Number to construct the Google-managed email
    project_number = subprocess.check_output(
        f"gcloud projects describe {PROJECT_ID} --format='value(projectNumber)'", 
        shell=True
    ).decode().strip()
    
    pubsub_service_agent = f"service-{project_number}@gcp-sa-pubsub.iam.gserviceaccount.com"
    print(f"   -> Configuring Google Pub/Sub Agent: {pubsub_service_agent}")

    # A) Allow Pub/Sub Agent to write to BigQuery (User Request)
    bq_roles = [
        "roles/bigquery.dataEditor",
        "roles/bigquery.metadataViewer"
    ]
    for role in bq_roles:
        run_cmd([
            "gcloud", "projects", "add-iam-policy-binding", PROJECT_ID,
            f"--member=serviceAccount:{pubsub_service_agent}",
            f"--role={role}",
            "--condition=None"
        ])
    print(f"      ✅ Granted BigQuery roles to Pub/Sub Agent.")


    re_service_agent = f"service-{project_number}@gcp-sa-aiplatform-re.iam.gserviceaccount.com"
    
    print(f"\n[4] CONFIGURING VERTEX AI REASONING ENGINE AGENT:")
    print(f"    Target Agent: {re_service_agent}")

    # Define the roles required for Spanner access
    re_roles = [
        "roles/spanner.databaseUser",  # Critical: Allows Read/Write to Spanner,
        "roles/bigquery.dataEditor"
    ]

    for role in re_roles:
        run_cmd([
            "gcloud", "projects", "add-iam-policy-binding", PROJECT_ID,
            f"--member=serviceAccount:{re_service_agent}",
            f"--role={role}",
            "--condition=None"
        ])
        print(f"      ✅ Granted {role} to Reasoning Engine Agent.")

def create_resources():
    print(f"🚀 Starting GCP Resource Setup for Project: {PROJECT_ID}...")

    # 1. Create Pub/Sub Topic for ingestion
    publisher = pubsub_v1.PublisherClient()
    topic_path = publisher.topic_path(PROJECT_ID, INPUT_TOPIC_ID)
    
    try:
        topic = publisher.create_topic(request={"name": topic_path})
        print(f"✅ Created Pub/Sub Topic: {topic.name}")
    except (AlreadyExists, Conflict):
        print(f"⚠️  Pub/Sub Topic already exists (Skipping creation).")


    # 1. Create Pub/Sub Topic for anomalies
    publisher = pubsub_v1.PublisherClient()
    topic_path = publisher.topic_path(PROJECT_ID, ANOMALIES_TOPIC_ID)
    
    try:
        topic = publisher.create_topic(request={"name": topic_path})
        print(f"✅ Created Pub/Sub Topic: {topic.name}")
    except (AlreadyExists, Conflict):
        print(f"⚠️  Pub/Sub Topic already exists (Skipping creation).")


    # 1. Create Pub/Sub Topic for configurations
    publisher = pubsub_v1.PublisherClient()
    topic_path = publisher.topic_path(PROJECT_ID, CONFIGURATIONS_TOPIC_ID)
    
    try:
        topic = publisher.create_topic(request={"name": topic_path})
        print(f"✅ Created Pub/Sub Topic: {topic.name}")
    except (AlreadyExists, Conflict):
        print(f"⚠️  Pub/Sub Topic already exists (Skipping creation).")

    # 2. Create BigQuery Dataset
    bq_client = bigquery.Client(project=PROJECT_ID, location = REGION)
    dataset_ref = f"{PROJECT_ID}.{BQ_DATASET}"
    
    
    try:
        bq_client.create_dataset(dataset_ref)
        print(f"✅ Created BigQuery Dataset: {dataset_ref}")
    except (AlreadyExists, Conflict):
        print(f"⚠️  BigQuery Dataset already exists (Skipping creation).")

    # 3. Create BigQuery Table with Schema
    table_ref = f"{dataset_ref}.{BQ_TABLE}"
    schema = [
        bigquery.SchemaField("timestamp", "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("slice_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("slice_type", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("location", "STRING", mode="NULLABLE"),
        bigquery.SchemaField("latency_ms", "FLOAT", mode="NULLABLE"),
        bigquery.SchemaField("throughput_mbps", "FLOAT", mode="NULLABLE"),
        bigquery.SchemaField("packet_loss_rate", "FLOAT", mode="NULLABLE"),
        bigquery.SchemaField("jitter_ms", "FLOAT", mode="NULLABLE"),
        bigquery.SchemaField("active_devices", "INTEGER", mode="NULLABLE"),
        bigquery.SchemaField("slice_load_percent", "FLOAT", mode="NULLABLE"),
    ]
    
    table = bigquery.Table(table_ref, schema=schema)
    try:
        bq_client.create_table(table)
        print(f"✅ Created BigQuery Table: {table_ref}")
    except (AlreadyExists, Conflict):
        print(f"⚠️  BigQuery Table already exists (Skipping creation).")

    # 4. Create BigQuery Subscription (Direct Write)
    subscriber = pubsub_v1.SubscriberClient()
    subscription_path = subscriber.subscription_path(PROJECT_ID, SUB_ID)
    
    # Configuration for BigQuery Subscription
    bigquery_config = pubsub_v1.types.BigQueryConfig(
        table=f"{PROJECT_ID}:{BQ_DATASET}.{BQ_TABLE}",
        use_topic_schema=False,
        write_metadata=False,
        drop_unknown_fields=True,
        use_table_schema=True  # <--- THIS WAS THE FIX
    )

    try:
        subscriber.create_subscription(
            request={
                "name": subscription_path,
                "topic": topic_path,
                "bigquery_config": bigquery_config
            }
        )
        print(f"✅ Created Pub/Sub BigQuery Subscription: {subscription_path}")
    except (AlreadyExists, Conflict):
        print(f"⚠️  Subscription already exists: {subscription_path}")
    except Exception as e:
        print(f"❌ Error creating subscription: {e}")
        print("\n!!! CRITICAL PERMISSION NOTE !!!")
        print("If the subscription creation failed, it is likely because the Google Pub/Sub Service Agent")
        print("does not have permission to write to your BigQuery table.")
        print_iam_instructions()
        return


def print_iam_instructions():
    print("\n" + "="*60)
    print("📋 IAM ROLE REQUIREMENTS")
    print("="*60)


    print("\n[1] FOR THIS SETUP SCRIPT TO WORK:")
    print("    You (the user running this) need: 'Owner' OR ('Pub/Sub Admin' AND 'BigQuery Admin')")

    print("\n[2] FOR THE SIMULATOR SCRIPT:")
    print("    The user/service account running 'simulator.py' needs:")
    print("    - roles/pubsub.publisher")
