function pubsub_to_adk_transform(message, metadata) {
  var output = {};
  var alertData = {};
  var inJson = message.data 
  // --- 1. Robust Decoding ---
  // We handle both raw string and object cases.
  try {
    if (typeof inJson === 'string') {
      alertData = JSON.parse(inJson);
    } else {
      alertData = inJson;
    }

    // --- 2. Context & Prompt Generation ---
    // Extract specific Telco fields
    var anomalyId = alertData.anomaly_id || "UNKNOWN_ANOMALY";
    var sliceId = alertData.slice_id || "UNKNOWN_SLICE";
    var type = alertData.slice_type || "General";
    var issue = alertData.anomaly_description || "Unspecified Anomaly";
    var latency = alertData.avg_latency || "N/A";
    var throughput = alertData.avg_throughput || "N/A";
    var loss = alertData.avg_packet_loss || "N/A";
    var detection_time = alertData.detection_time || "N/A";


    // Construct a natural language prompt for the Agent
    var prompt = 
      "SYSTEM ALERT: Network Anomaly Detected\n" +
      "--------------------------------------\n" +
      "ANOMALY ID: " + anomalyId +" \n" +
      "SLICE ID: " + sliceId + " (" + type + ")\n" +
      "ISSUE: " + issue + "\n" +
      "DETECTION_TIME: " + detection_time + "\n" +
      "METRICS:\n" +
      " - Latency: " + latency + "ms\n" +
      " - Throughput: " + throughput + "Mbps\n" +
      " - Packet Loss: " + loss + "\n" +
      "--------------------------------------\n" +
      "TASK: Analyze this metric deviation and recommend a configuration fix JSON.";


    // --- 3. Construct ADK Payload ---
    // The ADK 'stream_query' expects this specific structure

    var apiPayload = {
      "class_method": "stream_query",
      "input": {
          "message": {
              "role": "user",
              "parts": [
                  { "text": prompt }
              ]
          },
          "user_id": "auto-monitor"
      }
    };
  
    message.data = JSON.stringify(apiPayload);
    message.attributes = {}

    return  message 

  } catch (e) {
    // If parsing fails, create a fallback object
    alertData = { "error": "Raw decoding failed", "raw_data": inJson };
  }


}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { pubsub_to_adk_transform };
}