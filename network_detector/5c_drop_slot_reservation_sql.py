import os
from dotenv import load_dotenv

# Load configuration
load_dotenv()

PROJECT_ID = os.getenv('PROJECT_ID')
LOCATION = os.getenv('REGION', 'us-central1')
RESERVATION_ID = os.getenv('BQ_RESERVATION_ID', 'telco-cq-reservation')

def generate_delete_sql():
    # Construct unique names (must match creation logic)
    reservation_path = f"{PROJECT_ID}.region-{LOCATION}.{RESERVATION_ID}"
    assignment_name = f"assignment-{RESERVATION_ID}-cq"
    assignment_path = f"{reservation_path}.{assignment_name}"

    print("-" * 20 + " SQL: DELETE RESOURCES " + "-" * 20)

    sql = f"""
-- 1. Drop the Assignment (Must be done before dropping the reservation)
DROP ASSIGNMENT `{assignment_path}`;

-- 2. Drop the Reservation (Stops billing)
DROP RESERVATION `{reservation_path}`;
    """
    print(sql.strip())
    print("-" * 65)

if __name__ == "__main__":
    generate_delete_sql()