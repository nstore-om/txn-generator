from flask import Flask, request, jsonify, send_from_directory, make_response
import os, json
from txn_generator.generator import TxnGenerator

app = Flask(__name__, static_folder="static")

@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
gen = TxnGenerator(output_dir=OUTPUT_DIR)

@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/api/start", methods=["POST"])
def start():
    data = request.json
    tps = int(data.get("tps", 10))
    if gen.running:
        return jsonify({"error": "Already running"}), 400
    gen.start(tps)
    return jsonify({"ok": True, "tps": tps})

@app.route("/api/stop", methods=["POST"])
def stop():
    gen.stop()
    return jsonify({"ok": True, "total": gen.total_count})

@app.route("/api/tps", methods=["POST"])
def set_tps():
    data = request.json
    tps = int(data.get("tps", 10))
    gen.set_tps(tps)
    return jsonify({"ok": True, "tps": tps})

@app.route("/api/status")
def status():
    status_file = os.path.join(OUTPUT_DIR, "status.json")
    if os.path.exists(status_file):
        with open(status_file) as f:
            return jsonify(json.load(f))
    return jsonify({"running": gen.running, "tps": gen.tps, "total": gen.total_count, "file": ""})

if __name__ == "__main__":
    os.makedirs("static", exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print("Server running at http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
