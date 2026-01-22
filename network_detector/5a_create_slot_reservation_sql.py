import os
from dotenv import load_dotenv

# Load configuration
load_dotenv()

PROJECT_ID = os.getenv('PROJECT_ID')
# Note: In SQL DDL, location usually needs to be explicitly part of the path (e.g., us-central1)
LOCATION = os.getenv('REGION', 'us-central1')
RESERVATION_ID = os.getenv('BQ_RESERVATION_ID', 'telco-cq-reservation')
SLOTS = os.getenv('BQ_SLOT_CAPACITY', '100')
EDITION = os.getenv('BQ_EDITION', 'ENTERPRISE')

def generate_create_sql():
    # Construct unique names
    reservation_path = f"{PROJECT_ID}.region-{LOCATION}.{RESERVATION_ID}"
    assignment_name = f"assignment-{RESERVATION_ID}-cq"
    assignment_path = f"{reservation_path}.{assignment_name}"

    print("-" * 20 + " SQL: CREATE RESOURCES " + "-" * 20)
    
    sql = f"""
-- 1. Create the Reservation
CREATE RESERVATION `{reservation_path}`
OPTIONS (
  slot_capacity = {SLOTS},
  edition = '{EDITION}'
);

-- 2. Assign the Project's Continuous Queries to this Reservation
CREATE ASSIGNMENT `{assignment_path}`
OPTIONS (
  assignee = "projects/{PROJECT_ID}",
  job_type = "CONTINUOUS"
);
    """
    print(sql.strip())
    print("-" * 65)

if __name__ == "__main__":
    generate_create_sql()