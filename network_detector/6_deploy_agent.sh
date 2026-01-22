#!/bin/bash

# Check if .env file exists
if [ -f .env ]; then
  # Export variables from .env file
  export $(grep -v '^#' .env | xargs)
fi

# 3. Verify that required variables are set
if [ -z "$PROJECT_ID" ] || [ -z "$REGION" ] || [ -z "$STAGING_BUCKET" ] ; then
    echo "Error: One or more required variables (PROJECT_ID, REGION, STAGING_BUCKET) are missing in .env"
    exit 1
fi

# 4. Run the ADK deploy command"
echo "Target Project: $PROJECT_ID ($REGION)"
echo "Staging Bucket: $STAGING_BUCKET"

adk deploy agent_engine \
    --project="$PROJECT_ID" \
    --region="$REGION" \
    --staging_bucket="$STAGING_BUCKET" \
    --display_name="Telco network specialist" \
    adkagent