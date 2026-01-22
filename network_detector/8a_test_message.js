const transform = require('./8a_transform.js');

// 1. Define your input exactly as specified
// Note: We simulate the 'message' coming from Pub/Sub as a string.
var message = {"attributes": {}, "data": "{\"anomaly_id\":\"6035cce1-1fb4-48c2-b688-215cfd34cde0\",\"window_end\":\"2026-01-18T12:36:00Z\",\"detection_time\":\"2026-01-18T12:29:21.785Z\",\"slice_id\":\"slice-urllc-001\",\"slice_type\":\"URLLC\",\"avg_latency\":78.81,\"avg_throughput\":29.5,\"avg_packet_loss\":0.0006,\"anomaly_description\":\"CRITICAL: Sustained High Latency\"}"}
//var message = "{\"attributes\": {}, \"data\": {\"anomaly_id\":\"6035cce1-1fb4-48c2-b688-215cfd34cde0\",\"window_end\":\"2026-01-18T12:36:00Z\",\"detection_time\":\"2026-01-18T12:29:21.785Z\",\"slice_id\":\"slice-urllc-001\",\"slice_type\":\"URLLC\",\"avg_latency\":78.81,\"avg_throughput\":29.5,\"avg_packet_loss\":0.0006,\"anomaly_description\":\"CRITICAL: Sustained High Latency\"}}"

// 2. Define dummy metadata (Dataflow expects this argument, even if empty)
var metadata = {};

console.log("---------------------------------------------------");
console.log("🧪 TESTING: pubsub_to_adk_transform");
console.log("---------------------------------------------------");

try {
    // 3. Run the function
    var result = transform.pubsub_to_adk_transform(message, metadata);
    console.log(result)
    // 4. Decode the result (since the function returns a JSON string) to verify structure
    var parsedResult = result

    console.log("✅ TRANSFORMATION SUCCESSFUL");
    console.log("\n--- Generated API Payload Structure ---");
    console.log(JSON.stringify(parsedResult, null, 2));

    console.log("\n--- Validating Prompt Content ---");
    var generatedPrompt = JSON.parse(parsedResult.data).input.message.parts[0].text;
    console.log(generatedPrompt);

} catch (error) {
    console.error("❌ TEST FAILED:", error);
}


//run as: node 8a_test_message.js