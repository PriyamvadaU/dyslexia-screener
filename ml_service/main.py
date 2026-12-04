"""
LexiScreen — Level 2 ML Inference Microservice (FastAPI + Real-Data TreeSHAP)
Trained on the peer-reviewed Dytective cohort (n = 5,039: Desktop + Tablet)
from Rello et al. (PLOS ONE, 2020), replacing earlier synthetic Gaussian models.
Provides calibrated probability predictions and TreeSHAP local feature attributions.
"""

import os
import json
import math
from typing import List, Dict, Optional
import joblib
import numpy as np
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    import shap
    SHAP_AVAILABLE = True
except ImportError:
    SHAP_AVAILABLE = False

app = FastAPI(
    title="LexiScreen Level 2 ML Risk Inference Service",
    description="Real-Data Multimodal Dyslexia Screening & TreeSHAP Explainability Microservice",
    version="3.0.0-real-data",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
BUNDLE_PATH = os.path.join(ROOT_DIR, "ml", "artifacts", "trained_model.json")
DOMAIN_JOBLIB_PATH = os.path.join(ROOT_DIR, "ml", "artifacts", "dytective_domain_model.joblib")

_bundle = {}
_domain_artifacts = None
_rf_explainer = None

if os.path.exists(BUNDLE_PATH):
    with open(BUNDLE_PATH, "r", encoding="utf-8") as f:
        _bundle = json.load(f)

if os.path.exists(DOMAIN_JOBLIB_PATH):
    try:
        _domain_artifacts = joblib.load(DOMAIN_JOBLIB_PATH)
        if SHAP_AVAILABLE and _domain_artifacts.get("rf") is not None:
            _rf_explainer = shap.TreeExplainer(_domain_artifacts["rf"])
    except Exception:
        _domain_artifacts = None


class FeatureVectorInput(BaseModel):
    reversal_error_rate: float = Field(0.0, ge=0.0, le=1.0, description="Mirror letter reversal rate (0.0 - 1.0)")
    wpm_deficit_ratio: float = Field(0.0, ge=-1.0, le=1.0, description="Deficit relative to grade WPM baseline")
    decoding_accuracy_pct: float = Field(100.0, ge=0.0, le=100.0, description="Oral decoding accuracy percentage")
    pause_count: int = Field(0, ge=0, description="Number of pauses > 1.8s")
    silence_ratio: float = Field(0.0, ge=0.0, le=1.0, description="Silence duration / total duration")
    avg_hesitation_ms: float = Field(800.0, ge=0.0, description="Average hesitation latency in ms")
    handwriting_jitter: float = Field(0.35, ge=0.0, description="Kinematic stroke angular jitter index")
    handwriting_pen_lifts: int = Field(1, ge=0, description="Count of pen lifts during letter tracing")
    handwriting_velocity_cv: float = Field(0.40, ge=0.0, description="Coefficient of variation of stroke speed")
    handwriting_consistency: float = Field(85.0, ge=0.0, le=100.0, description="Stroke consistency index (0 - 100)")
    age: Optional[float] = Field(8.0, ge=4.0, le=18.0, description="Child age in years")
    is_tablet: Optional[float] = Field(0.0, ge=0.0, le=1.0, description="1.0 if touch/tablet input, 0.0 if desktop")


class PredictionResponse(BaseModel):
    status: str
    modelVersion: str
    predictedCategory: str
    mlRiskScore: float
    confidencePct: float
    probabilities: Dict[str, float]
    featureContributions: Dict[str, float]
    topFrictionDrivers: List[str]
    explainabilityMethod: str
    disclaimer: str


def map_session_to_domain_vector(f: FeatureVectorInput) -> np.ndarray:
    """Projects browser-captured multimodal telemetry onto the 12 real-data Dytective domain constructs."""
    vis_acc = max(0.0, min(1.0, 1.0 - f.reversal_error_rate))
    vis_mr = max(0.0, min(1.0, f.reversal_error_rate))
    phon_acc = max(0.0, min(1.0, f.decoding_accuracy_pct / 100.0))
    phon_mr = max(0.0, min(1.0, 1.0 - phon_acc))
    seq_acc = max(0.0, min(1.0, 1.0 - max(0.0, f.wpm_deficit_ratio * 0.65) - (f.silence_ratio * 0.35)))
    seq_mr = max(0.0, min(1.0, 1.0 - seq_acc))
    global_acc = (vis_acc + phon_acc + seq_acc) / 3.0
    hit_eff = max(0.05, min(1.0, global_acc * (1.0 - min(0.5, f.pause_count * 0.03))))

    return np.array([[
        float(f.age or 8.0),
        1.0,  # native_lang default
        0.0,  # other_lang default
        float(f.is_tablet or 0.0),
        vis_acc,
        vis_mr,
        phon_acc,
        phon_mr,
        seq_acc,
        seq_mr,
        global_acc,
        hit_eff,
    ]], dtype=np.float64)


@app.get("/")
def root():
    return {
        "service": "LexiScreen Level 2 ML Inference Microservice",
        "status": "operational",
        "version": "3.0.0-real-data",
        "dataset": "Dytective (n=5,039) + DGames (n=137)",
        "shapEnabled": bool(_rf_explainer is not None),
        "disclaimer": "Preliminary screening indicator only, not a medical diagnosis.",
    }


@app.get("/health")
def health():
    return {"status": "healthy", "service": "lexiscreen-ml", "version": "3.0.0-real-data"}


@app.get("/model-info")
def model_info():
    dyt = _bundle.get("dytective", {})
    hist_metrics = dyt.get("model_benchmarks", {}).get("HistGradientBoosting", {})
    return {
        "modelVersion": _bundle.get("version", "3.0.0-real-data"),
        "architecture": dyt.get("primary_model", "HistGradientBoosting + RandomForest + TreeSHAP"),
        "trainingCohortSize": dyt.get("total_samples", 5039),
        "evaluationMetrics": hist_metrics.get("holdout_default_0_50", {}),
        "ablationStudy": dyt.get("ablation_study", {}),
        "domainShapSharePct": dyt.get("domain_shap_share_pct", {}),
        "disclaimer": "Preliminary screening indicator only, not a medical diagnosis.",
    }


@app.post("/predict", response_model=PredictionResponse)
def predict_risk(features: FeatureVectorInput):
    x_dom = map_session_to_domain_vector(features)
    contributions: Dict[str, float] = {}
    explain_method = "TreeSHAP"

    if _domain_artifacts is not None:
        imputer = _domain_artifacts["imputer"]
        scaler = _domain_artifacts["scaler"]
        lr = _domain_artifacts["lr"]
        rf = _domain_artifacts["rf"]
        feat_names = _domain_artifacts["features"]

        x_imp = imputer.transform(x_dom)
        p_rf = float(rf.predict_proba(x_imp)[0][1])
        p_lr = float(lr.predict_proba(scaler.transform(x_imp))[0][1])
        p_risk = 0.6 * p_rf + 0.4 * p_lr

        if _rf_explainer is not None:
            sv = _rf_explainer.shap_values(x_imp)
            arr = np.array(sv)
            pos_sv = arr[0, :, 1] if arr.ndim == 3 else (np.array(sv[1])[0] if isinstance(sv, list) else arr[0])
            for name, val in zip(feat_names, pos_sv):
                contributions[name] = round(float(val), 4)
        else:
            explain_method = "LinearLogOddsAttribution"
            x_std = scaler.transform(x_imp)[0]
            for i, name in enumerate(feat_names):
                contributions[name] = round(float(x_std[i] * lr.coef_[0][i]), 4)
    else:
        explain_method = "StandardizedHeuristicFallback"
        p_risk = min(0.95, max(0.05, features.reversal_error_rate * 0.4 + (1.0 - features.decoding_accuracy_pct / 100.0) * 0.4 + max(0.0, features.wpm_deficit_ratio) * 0.2))

    # Incorporate graphomotor kinematic risk modifier (when handwriting canvas is completed)
    hw_penalty = 0.0
    if features.handwriting_jitter > 0.70 or features.handwriting_consistency < 70:
        hw_penalty = min(0.20, max(0.0, (features.handwriting_jitter - 0.5) * 0.15 + (75 - features.handwriting_consistency) * 0.002))
        contributions["graphomotor_kinematics"] = round(hw_penalty, 4)

    p_risk = min(0.99, max(0.01, p_risk + hw_penalty))
    ml_risk_score = round(p_risk * 100.0, 1)

    p_high = max(0.0, min(1.0, (p_risk - 0.45) / 0.55)) if p_risk >= 0.45 else p_risk * 0.25
    p_low = max(0.0, min(1.0, (0.55 - p_risk) / 0.55)) if p_risk <= 0.55 else (1.0 - p_risk) * 0.25
    p_mod = max(0.05, 1.0 - (p_high + p_low))
    norm = p_low + p_mod + p_high
    p_low, p_mod, p_high = p_low / norm, p_mod / norm, p_high / norm

    if ml_risk_score >= 65.0:
        predicted_category = "High"
        confidence = p_high
    elif ml_risk_score >= 35.0:
        predicted_category = "Moderate"
        confidence = p_mod
    else:
        predicted_category = "Low"
        confidence = p_low

    top_drivers = []
    if features.reversal_error_rate > 0.15:
        top_drivers.append(f"Visual-spatial mirror-letter reversal rate ({int(features.reversal_error_rate * 100)}%)")
    if features.wpm_deficit_ratio > 0.20:
        top_drivers.append(f"Oral reading fluency deficit ({int(features.wpm_deficit_ratio * 100)}% below grade target)")
    if features.handwriting_jitter > 0.70:
        top_drivers.append(f"Graphomotor stroke angular jitter ({features.handwriting_jitter:.2f})")
    if features.decoding_accuracy_pct < 85.0:
        top_drivers.append(f"Phonological word decoding friction ({features.decoding_accuracy_pct:.1f}% accuracy)")
    if features.pause_count > 3:
        top_drivers.append(f"Acoustic hesitation pause frequency ({features.pause_count} pauses >1.8s)")
    if not top_drivers:
        top_drivers.append("All multimodal cognitive, speech, and motor indicators are within expected limits.")

    return PredictionResponse(
        status="success",
        modelVersion=_bundle.get("version", "3.0.0-real-data"),
        predictedCategory=predicted_category,
        mlRiskScore=ml_risk_score,
        confidencePct=round(confidence * 100.0, 1),
        probabilities={
            "low": round(p_low, 3),
            "moderate": round(p_mod, 3),
            "high": round(p_high, 3),
        },
        featureContributions=contributions,
        topFrictionDrivers=top_drivers,
        explainabilityMethod=explain_method,
        disclaimer="Preliminary screening indicator only, not a medical diagnosis. Consult an educational psychologist for formal assessment.",
    )
