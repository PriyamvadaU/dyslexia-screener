"""
Dyslexia Risk Screening ML Microservice
=======================================
A lightweight REST API serving Random Forest predictions trained on the peer-reviewed
DGames dataset for language-independent cognitive markers (auditory rhythm and visual-spatial tracking).

Deployment: Designed for Render / containerized deployment with Gunicorn.
Author: Antigravity AI Engineering Team
"""

import os
import sys
import logging
import joblib
import numpy as np
from flask import Flask, request, jsonify
from flask_cors import CORS

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("ml-microservice")

# Initialize Flask application
app = Flask(__name__)

# Enable Cross-Origin Resource Sharing (CORS) across all origins
CORS(app, resources={r"/*": {"origins": "*"}})

# Define paths to serialized artifacts
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "dyslexia_model.pkl")
SCALER_PATH = os.path.join(BASE_DIR, "feature_scaler.pkl")

# Exact expected feature keys and strict sequence
FEATURE_KEYS = [
    "mus_hits_0",
    "mus_misses_0",
    "vis_hits_1_4",
    "vis_misses_1_4"
]

# Lazy-loaded artifact references
_model = None
_scaler = None

def get_artifacts():
    """
    Loads and caches the Random Forest model and StandardScaler artifacts using joblib.
    """
    global _model, _scaler
    if _model is None:
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(f"Model artifact not found at {MODEL_PATH}")
        logger.info(f"Loading model artifact from {MODEL_PATH} via joblib...")
        _model = joblib.load(MODEL_PATH)

    if _scaler is None:
        if not os.path.exists(SCALER_PATH):
            raise FileNotFoundError(f"Scaler artifact not found at {SCALER_PATH}")
        logger.info(f"Loading scaler artifact from {SCALER_PATH} via joblib...")
        _scaler = joblib.load(SCALER_PATH)

    return _model, _scaler


# Pre-warm artifacts on application startup
try:
    get_artifacts()
    logger.info("Machine learning model and feature scaler initialized successfully.")
except Exception as init_err:
    logger.warning(f"Deferred artifact loading: {init_err}")


@app.route("/", methods=["GET"])
def index():
    """Service metadata and health summary."""
    return jsonify({
        "service": "Dyslexia Screening ML Inference Microservice",
        "version": "1.0.0",
        "status": "online",
        "endpoints": {
            "health": "GET /health",
            "predict": "POST /predict"
        }
    }), 200


@app.route("/health", methods=["GET"])
def health():
    """
    Health check probe endpoint.
    Returns status: awake to mitigate Render cold starts and signal readiness to load balancers.
    """
    return jsonify({"status": "awake"}), 200


@app.route("/predict", methods=["POST"])
def predict():
    """
    ML Prediction Endpoint.
    
    Accepts JSON payload with exactly four keys:
      - mus_hits_0: Musical/auditory rhythm hits
      - mus_misses_0: Musical/auditory rhythm misses
      - vis_hits_1_4: Visual-spatial tracking hits
      - vis_misses_1_4: Visual-spatial tracking misses
      
    Pipeline:
      1. Validates presence and types of the four telemetry features.
      2. Loads model and scaler using joblib.
      3. Formats values into a 2D numpy array in exact order: [mus_hits_0, mus_misses_0, vis_hits_1_4, vis_misses_1_4].
      4. Transforms feature vector using the StandardScaler.
      5. Generates risk probability via model.predict_proba().
      6. Returns JSON: {"risk_score": float, "is_at_risk": boolean} where is_at_risk is True if risk_score > 0.5.
    """
    # 1. Parse JSON payload
    payload = request.get_json(silent=True)
    if not payload or not isinstance(payload, dict):
        return jsonify({
            "error": "Invalid payload. Request body must be a valid JSON object."
        }), 400

    # 2. Check for missing keys
    missing = [key for key in FEATURE_KEYS if key not in payload]
    if missing:
        return jsonify({
            "error": f"Missing required telemetry keys: {missing}",
            "expected_keys": FEATURE_KEYS
        }), 400

    # 3. Load model and scaler artifacts using joblib
    try:
        model, scaler = get_artifacts()
    except Exception as load_err:
        logger.error(f"Failed to load ML artifacts: {load_err}")
        return jsonify({
            "error": "Inference service unavailable: Model artifacts could not be loaded."
        }), 503

    # 4. Extract and validate numerical types, formatting into 2D numpy array
    try:
        raw_features = [
            float(payload["mus_hits_0"]),
            float(payload["mus_misses_0"]),
            float(payload["vis_hits_1_4"]),
            float(payload["vis_misses_1_4"])
        ]
    except (ValueError, TypeError) as type_err:
        return jsonify({
            "error": f"Invalid feature value: All four telemetry inputs must be numeric numbers. Details: {type_err}"
        }), 400

    feature_array = np.array([raw_features], dtype=np.float64)

    # 5. Transform the data using the scaler
    try:
        scaled_features = scaler.transform(feature_array)
    except Exception as scale_err:
        logger.error(f"Scaler transformation error: {scale_err}")
        return jsonify({
            "error": f"Feature scaling failed: {scale_err}"
        }), 500

    # 6. Predict probability using model.predict_proba()
    try:
        probabilities = model.predict_proba(scaled_features)
        # Class 1 corresponds to dyslexia risk indicator (positive class)
        if probabilities.shape[1] > 1:
            risk_score = float(probabilities[0][1])
        else:
            risk_score = float(probabilities[0][0])
            
        is_at_risk = bool(risk_score > 0.5)

    except Exception as pred_err:
        logger.error(f"Model prediction error: {pred_err}")
        return jsonify({
            "error": f"Prediction inference failed: {pred_err}"
        }), 500

    logger.info(f"Prediction generated: risk_score={risk_score:.4f}, is_at_risk={is_at_risk}")

    # 7. Return JSON response
    return jsonify({
        "risk_score": float(np.round(risk_score, 4)),
        "is_at_risk": is_at_risk
    }), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    logger.info(f"Starting Dyslexia Screener Flask Server on port {port}...")
    app.run(host="0.0.0.0", port=port, debug=False)
