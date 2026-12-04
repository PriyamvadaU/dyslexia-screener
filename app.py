"""
Dyslexia Risk Screening ML Microservice (Real-Data DGames + TreeSHAP)
====================================================================
Lightweight REST API serving Random Forest predictions trained on the real,
peer-reviewed DGames dataset (Rauschenberger et al., 2022; n = 137 children,
Zenodo DOI: 10.5281/zenodo.14416575) for language-independent cognitive markers
(auditory rhythm synchronization and visual-spatial tracking), augmented with
exact TreeSHAP local feature attributions.
"""

import os
import sys
import logging
import joblib
import numpy as np
import pandas as pd
from flask import Flask, request, jsonify
from flask_cors import CORS

try:
    import shap
    SHAP_AVAILABLE = True
except ImportError:
    SHAP_AVAILABLE = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("ml-microservice")

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "dyslexia_model.pkl")
SCALER_PATH = os.path.join(BASE_DIR, "feature_scaler.pkl")

FEATURE_KEYS = [
    "mus_hits_0",
    "mus_misses_0",
    "vis_hits_1_4",
    "vis_misses_1_4",
]

FEATURE_LABELS = {
    "mus_hits_0": "Auditory Rhythm Sync Hits",
    "mus_misses_0": "Auditory Rhythm Sync Misses",
    "vis_hits_1_4": "Visual-Spatial Tracking Hits",
    "vis_misses_1_4": "Visual-Spatial Tracking Misses",
}

_model = None
_scaler = None
_explainer = None


def get_artifacts():
    """Loads and caches the Random Forest model, StandardScaler, and TreeSHAP explainer."""
    global _model, _scaler, _explainer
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

    if _explainer is None and SHAP_AVAILABLE and _model is not None:
        try:
            _explainer = shap.TreeExplainer(_model)
            logger.info("TreeSHAP explainer initialized for DGames Random Forest.")
        except Exception as shap_err:
            logger.warning(f"TreeSHAP initialization skipped: {shap_err}")

    return _model, _scaler, _explainer


try:
    get_artifacts()
    logger.info("Machine learning model and feature scaler initialized successfully.")
except Exception as init_err:
    logger.warning(f"Deferred artifact loading: {init_err}")


@app.route("/", methods=["GET"])
def index():
    """Service metadata and health summary."""
    return jsonify({
        "service": "Dyslexia Screening ML Inference Microservice (DGames + TreeSHAP)",
        "version": "2.0.0",
        "dataset": "DGamesDataSet (n=137, Zenodo DOI: 10.5281/zenodo.14416575)",
        "explainability": "TreeSHAP" if SHAP_AVAILABLE else "FeatureImportanceFallback",
        "status": "online",
        "endpoints": {
            "health": "GET /health",
            "predict": "POST /predict",
        },
    }), 200


@app.route("/health", methods=["GET"])
def health():
    """Health check probe endpoint to mitigate Render cold starts."""
    return jsonify({"status": "awake", "shap_enabled": SHAP_AVAILABLE}), 200


@app.route("/predict", methods=["POST"])
def predict():
    """
    ML Prediction Endpoint with TreeSHAP Local Explainability.
    Accepts JSON payload with the four sensorimotor telemetry keys:
      - mus_hits_0, mus_misses_0, vis_hits_1_4, vis_misses_1_4
    """
    payload = request.get_json(silent=True)
    if not payload or not isinstance(payload, dict):
        return jsonify({"error": "Invalid payload. Request body must be a valid JSON object."}), 400

    missing = [key for key in FEATURE_KEYS if key not in payload]
    if missing:
        return jsonify({
            "error": f"Missing required telemetry keys: {missing}",
            "expected_keys": FEATURE_KEYS,
        }), 400

    try:
        model, scaler, explainer = get_artifacts()
    except Exception as load_err:
        logger.error(f"Failed to load ML artifacts: {load_err}")
        return jsonify({"error": "Inference service unavailable: Model artifacts could not be loaded."}), 503

    try:
        raw_features = [
            float(payload["mus_hits_0"]),
            float(payload["mus_misses_0"]),
            float(payload["vis_hits_1_4"]),
            float(payload["vis_misses_1_4"]),
        ]
    except (ValueError, TypeError) as type_err:
        return jsonify({
            "error": f"Invalid feature value: All four telemetry inputs must be numeric. Details: {type_err}"
        }), 400

    feature_df = pd.DataFrame([raw_features], columns=FEATURE_KEYS)

    try:
        scaled_features = scaler.transform(feature_df)
    except Exception as scale_err:
        logger.error(f"Scaler transformation error: {scale_err}")
        return jsonify({"error": f"Feature scaling failed: {scale_err}"}), 500

    try:
        probabilities = model.predict_proba(scaled_features)
        risk_score = float(probabilities[0][1]) if probabilities.shape[1] > 1 else float(probabilities[0][0])
        is_at_risk = bool(risk_score > 0.5)

        shap_contributions = {}
        top_drivers = []

        if explainer is not None:
            sv = explainer.shap_values(scaled_features)
            arr = np.array(sv)
            if arr.ndim == 3:
                # (n_samples, n_features, n_classes) -> positive class 1
                pos_sv = arr[0, :, 1]
            elif isinstance(sv, list) and len(sv) > 1:
                pos_sv = np.array(sv[1])[0]
            else:
                pos_sv = arr[0]

            for idx, key in enumerate(FEATURE_KEYS):
                shap_contributions[key] = round(float(pos_sv[idx]), 4)

            ordered = sorted(shap_contributions.items(), key=lambda x: abs(x[1]), reverse=True)
            for key, val in ordered[:2]:
                direction = "increases" if val > 0 else "reduces"
                top_drivers.append(f"{FEATURE_LABELS[key]} {direction} risk indicator (SHAP {val:+.3f})")
        else:
            # Standardized directional attribution fallback
            importances = getattr(model, "feature_importances_", [0.25] * 4)
            for idx, key in enumerate(FEATURE_KEYS):
                shap_contributions[key] = round(float(scaled_features[0][idx] * importances[idx]), 4)

    except Exception as pred_err:
        logger.error(f"Model prediction error: {pred_err}")
        return jsonify({"error": f"Prediction inference failed: {pred_err}"}), 500

    logger.info(f"Prediction generated: risk_score={risk_score:.4f}, is_at_risk={is_at_risk}")

    return jsonify({
        "risk_score": float(np.round(risk_score, 4)),
        "is_at_risk": is_at_risk,
        "shap_contributions": shap_contributions,
        "top_drivers": top_drivers,
        "model_source": "DGamesDataSet (n=137, Real Cohort)",
    }), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    logger.info(f"Starting Dyslexia Screener Flask Server on port {port}...")
    app.run(host="0.0.0.0", port=port, debug=False)
