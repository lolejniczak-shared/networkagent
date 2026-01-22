import time
import json
import random
import os
import datetime
import uuid
from google.cloud import pubsub_v1
from dotenv import load_dotenv

load_dotenv()

LOG_FILE = "anomaly_ground_truth.json" # <--- Local file for verification

PROJECT_ID = os.getenv('PROJECT_ID')
TOPIC_ID = os.getenv('INGESTION_PUBSUB_TOPIC_ID')
LOCATION = os.getenv('REGION', 'us-central1')

publisher = pubsub_v1.PublisherClient()
topic_path = publisher.topic_path(PROJECT_ID, TOPIC_ID)

# --- CONFIGURATION ---
ANOMALY_CHANCE = 0.05       # 5% chance to start an anomaly per cycle
ANOMALY_DURATION = 300      # 5 Minutes (to trigger 5-min window alerts)
CYCLE_SLEEP = 2             # Seconds between data pushes

# Define Slices
SLICES = [
    {"id": "slice-embb-001", "type": "eMBB"},   # Streaming
    {"id": "slice-urllc-001", "type": "URLLC"}, # Auto Driving
    {"id": "slice-mmtc-001", "type": "mMTC"},    # IoT
    {"id": "slice-embb-002", "type": "eMBB"},   # Streaming
]

class AnomalyController:
    def __init__(self):
        self.active_anomaly = None
        self.start_time = None
        self.end_time = None


    def log_anomaly_start(self, anomaly_data):
        """Writes the anomaly start event to a local JSON file."""
        record = {
            "event": "ANOMALY_START",
            "anomaly_id": anomaly_data['id'],
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "slice_id": anomaly_data['slice_id'],
            "anomaly_type": anomaly_data['type'],
            "target_metric": anomaly_data['metric'],
            "duration_seconds": ANOMALY_DURATION,
            "forced_range": {
                "min": anomaly_data['value_min'],
                "max": anomaly_data['value_max']
            }
        }
        
        # Append to file (JSON Lines format)
        try:
            with open(LOG_FILE, "a") as f:
                f.write(json.dumps(record) + "\n")
            print(f"   📝 Logged to local file: {LOG_FILE}")
        except Exception as e:
            print(f"   ❌ Error writing to log file: {e}")


    def try_trigger_anomaly(self):
        """Randomly decides to start a controlled anomaly if none is active."""
        if self.active_anomaly:
            return

        if random.random() < ANOMALY_CHANCE:
            target_slice = random.choice(SLICES)
            self.start_time = time.time()
            self.end_time = self.start_time + ANOMALY_DURATION
            anomaly_id = str(uuid.uuid4())
            
            # Define specific anomaly scenarios per slice type
            if target_slice['type'] == 'URLLC':
                self.active_anomaly = {
                    "id": anomaly_id,
                    "slice_id": target_slice['id'],
                    "type": "URLLC_HIGH_LATENCY",
                    "metric": "latency_ms",
                    "value_min": 60,  # Normal is < 5
                    "value_max": 100,
                    "desc": "CRITICAL: Sustained High Latency"
                }
            elif target_slice['type'] == 'eMBB':
                self.active_anomaly = {
                    "id": anomaly_id,
                    "slice_id": target_slice['id'],
                    "type": "EMBB_LOW_THROUGHPUT",
                    "metric": "throughput_mbps",
                    "value_min": 10,  # Normal is > 100
                    "value_max": 50,
                    "desc": "WARNING: Sustained Low Throughput"
                }
            elif target_slice['type'] == 'mMTC':
                self.active_anomaly = {
                    "id": anomaly_id,
                    "slice_id": target_slice['id'],
                    "type": "MMTC_PACKET_LOSS",
                    "metric": "packet_loss_rate",
                    "value_min": 0.10, # Normal is < 0.001
                    "value_max": 0.20, # 20% loss
                    "desc": "WARNING: High Packet Loss"
                }

            print("\n" + "!"*60)
            print(f"🚨 STARTING CONTROLLED ANOMALY: {self.active_anomaly['type']}")
            print(f"   Target: {self.active_anomaly['slice_id']}")
            print(f"   Duration: {ANOMALY_DURATION} seconds")
            print(f"   Forcing {self.active_anomaly['metric']} to range [{self.active_anomaly['value_min']} - {self.active_anomaly['value_max']}]")
            print("!"*60 + "\n")

            # Log to File
            self.log_anomaly_start(self.active_anomaly)
            print("\n")

    def get_override(self, slice_id, metric_name, current_val):
        """Returns the anomaly value if active, otherwise returns normal value."""
        if not self.active_anomaly:
            return current_val

        # Check if anomaly is over
        if time.time() > self.end_time:
            print(f"\n✅ Anomaly Finished: {self.active_anomaly['type']} on {self.active_anomaly['slice_id']}\n")
            self.active_anomaly = None
            return current_val

        # Apply override if this is the target slice and metric
        if self.active_anomaly['slice_id'] == slice_id and self.active_anomaly['metric'] == metric_name:
            return random.uniform(self.active_anomaly['value_min'], self.active_anomaly['value_max'])
        
        return current_val

    def print_status(self):
        if self.active_anomaly and int(time.time()) % 30 == 0:
            remaining = int(self.end_time - time.time())
            print(f"   [ANOMALY ACTIVE] {self.active_anomaly['type']} | Remaining: {remaining}s")

# Instantiate Controller
controller = AnomalyController()

def generate_telemetry(slice_profile):
    slice_type = slice_profile['type']
    
    # --- 1. Generate Normal Baseline ---
    if slice_type == "eMBB":
        latency = random.uniform(10, 40)
        throughput = random.uniform(200, 800)
        packet_loss = random.uniform(0.001, 0.01)
    elif slice_type == "URLLC":
        latency = random.uniform(1, 5)
        throughput = random.uniform(10, 50)
        packet_loss = random.uniform(0.0001, 0.001)
    elif slice_type == "mMTC":
        latency = random.uniform(50, 150)
        throughput = random.uniform(0.1, 5)
        packet_loss = random.uniform(0.01, 0.05)

    # --- 2. Apply Anomalies ---
    # The controller checks if an anomaly is active for this slice/metric and overrides it
    latency = controller.get_override(slice_profile['id'], "latency_ms", latency)
    throughput = controller.get_override(slice_profile['id'], "throughput_mbps", throughput)
    packet_loss = controller.get_override(slice_profile['id'], "packet_loss_rate", packet_loss)

    # Rounding
    return {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "slice_id": slice_profile['id'],
        "slice_type": slice_type,
        "location": LOCATION,
        "latency_ms": round(latency, 2),
        "throughput_mbps": round(throughput, 2),
        "packet_loss_rate": round(packet_loss, 5),
        "jitter_ms": round(random.uniform(1, 10), 3),
        "active_devices": random.randint(50, 5000),
        "slice_load_percent": round(random.uniform(20, 80), 2)
    }

def run_simulation():
    print(f"📡 Simulator started. Project: {PROJECT_ID}")
    print(f"   Anomalies enabled: {ANOMALY_DURATION}s duration to trigger windowed alerts.")
    print(f"📝 Ground Truth Log: {LOG_FILE}")
    print("Press Ctrl+C to stop.\n")
    
    try:
        while True:
            controller.try_trigger_anomaly()
            controller.print_status()

            for slice_profile in SLICES:
                data = generate_telemetry(slice_profile)
                
                # Publish
                data_str = json.dumps(data)
                publisher.publish(topic_path, data_str.encode("utf-8"))
                
                # Visual Feedback for Anomaly
                status_marker = " "
                if controller.active_anomaly and controller.active_anomaly['slice_id'] == data['slice_id']:
                    status_marker = "🔥" # Fire icon for bad data

                print(f"{status_marker} [{data['slice_type']}] Latency: {data['latency_ms']}ms | T-put: {data['throughput_mbps']} | Loss: {data['packet_loss_rate']}")

            time.sleep(CYCLE_SLEEP)

    except KeyboardInterrupt:
        print("\n🛑 Simulation stopped.")

if __name__ == "__main__":
    run_simulation()