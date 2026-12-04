"""
LexiScreen / EarlyLearn — Real-Data Multimodal Dyslexia Screening ML Pipeline
=============================================================================
Replaces all synthetic Gaussian data with peer-reviewed, open-access empirical datasets:
  1. Dytective Online Gamified Screening Cohort (Rello et al., PLOS ONE 2020):
       - Dyt-desktop.csv (n = 3,644) + Dyt-tablet.csv (n = 1,395) => n = 5,039 real participants.
  2. DGames Language-Independent Sensorimotor Cohort (Rauschenberger et al., 2022):
       - dataset_dgames.csv (n = 137 children, Zenodo DOI: 10.5281/zenodo.14416575).

Outputs:
  - Evaluates Logistic Regression, Random Forest, Extra Trees, and HistGradientBoosting
    using 10-fold Stratified CV (no data leakage) and 20% Stratified Held-Out Testing.
  - Performs a 5-condition Modality Ablation Study (Demographics, Visual, Phonological, Sequential, Multimodal).
  - Computes exact TreeSHAP global and local feature attributions.
  - Exports:
      * dyslexia_model.pkl & feature_scaler.pkl (real-data DGames sensorimotor model for Flask app.py)
      * ml/artifacts/dytective_histgb.joblib & dytective_domain_model.joblib (for FastAPI + TreeSHAP)
      * ml/artifacts/trained_model.json & backend/src/ml/models/trained_model.json
      * ml/artifacts/figures/*.png (Confusion Matrix, ROC Curves, Ablation Study, SHAP Summary)
"""

import os
import json
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
import shap

from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_predict
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import (
    RandomForestClassifier,
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
)
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    confusion_matrix,
    roc_curve,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
ARTIFACTS_DIR = os.path.join(BASE_DIR, "artifacts")
FIGURES_DIR = os.path.join(ARTIFACTS_DIR, "figures")
BACKEND_MODEL_DIR = os.path.join(ROOT_DIR, "backend", "src", "ml", "models")

os.makedirs(ARTIFACTS_DIR, exist_ok=True)
os.makedirs(FIGURES_DIR, exist_ok=True)
os.makedirs(BACKEND_MODEL_DIR, exist_ok=True)


def build_dytective_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Extracts 179 leak-free cognitive + demographic + domain-aggregate features.
    Recomputes Accuracy_i = Hits_i / Clicks_i and Missrate_i = Misses_i / Clicks_i
    to eliminate upstream CSV decimal-formatting anomalies (e.g., 0.125 -> 125.0).
    """
    cols = {
        "age": pd.to_numeric(df["Age"], errors="coerce"),
        "native_lang": (df["Nativelang"] == "Yes").astype(float),
        "other_lang": (df["Otherlang"] == "Yes").astype(float),
        "is_tablet": df["is_tablet"].astype(float),
    }

    acc_cols_list = []
    miss_cols_list = []
    hit_cols_list = []
    miss_cnt_cols_list = []
    click_cols_list = []

    for i in range(1, 33):
        c = pd.to_numeric(df[f"Clicks{i}"], errors="coerce")
        h = pd.to_numeric(df[f"Hits{i}"], errors="coerce")
        m = pd.to_numeric(df[f"Misses{i}"], errors="coerce")
        acc = np.where(c > 0, np.clip(h / c, 0.0, 1.0), 0.0)
        mr = np.where(c > 0, np.clip(m / c, 0.0, 1.0), 0.0)

        cols[f"Clicks{i}"] = c
        cols[f"Hits{i}"] = h
        cols[f"Misses{i}"] = m
        cols[f"Accuracy{i}"] = acc
        cols[f"Missrate{i}"] = mr

        click_cols_list.append(c)
        hit_cols_list.append(h)
        miss_cnt_cols_list.append(m)
        acc_cols_list.append(acc)
        miss_cols_list.append(mr)

    acc_df = pd.DataFrame({f"a{i}": acc_cols_list[i] for i in range(32)})
    mr_df = pd.DataFrame({f"m{i}": miss_cols_list[i] for i in range(32)})
    hits_df = pd.DataFrame({f"h{i}": hit_cols_list[i] for i in range(32)})
    misses_df = pd.DataFrame({f"ms{i}": miss_cnt_cols_list[i] for i in range(32)})
    clicks_df = pd.DataFrame({f"cl{i}": click_cols_list[i] for i in range(32)})

    # Domain 1: Visual-Spatial & Grapheme Discrimination (Rounds 1-12)
    cols["vis_accuracy"] = acc_df.iloc[:, 0:12].mean(axis=1)
    cols["vis_missrate"] = mr_df.iloc[:, 0:12].mean(axis=1)
    cols["vis_hits_sum"] = hits_df.iloc[:, 0:12].sum(axis=1)
    cols["vis_misses_sum"] = misses_df.iloc[:, 0:12].sum(axis=1)

    # Domain 2: Phonological & Syllabic Decoding (Rounds 13-22)
    cols["phon_accuracy"] = acc_df.iloc[:, 12:22].mean(axis=1)
    cols["phon_missrate"] = mr_df.iloc[:, 12:22].mean(axis=1)
    cols["phon_hits_sum"] = hits_df.iloc[:, 12:22].sum(axis=1)
    cols["phon_misses_sum"] = misses_df.iloc[:, 12:22].sum(axis=1)

    # Domain 3: Sequential Fluency, Lexical Scanning & Memory (Rounds 23-32)
    cols["seq_accuracy"] = acc_df.iloc[:, 22:32].mean(axis=1)
    cols["seq_missrate"] = mr_df.iloc[:, 22:32].mean(axis=1)
    cols["seq_hits_sum"] = hits_df.iloc[:, 22:32].sum(axis=1)
    cols["seq_misses_sum"] = misses_df.iloc[:, 22:32].sum(axis=1)

    # Global performance ratios
    cols["global_accuracy"] = acc_df.mean(axis=1)
    cols["global_missrate"] = mr_df.mean(axis=1)
    total_hits = hits_df.sum(axis=1)
    total_clicks = clicks_df.sum(axis=1)
    cols["hit_efficiency"] = np.where(total_clicks > 0, total_hits / total_clicks, 0.0)

    return pd.DataFrame(cols)


def compute_metrics(y_true, y_prob, threshold=0.5):
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred)
    tn, fp, fn, tp = cm.ravel()
    sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    return {
        "threshold": round(float(threshold), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "sensitivity_recall": round(float(sens), 4),
        "specificity": round(float(spec), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "f1_positive": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "f1_macro": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "confusion_matrix": cm.tolist(),
        "tn_fp_fn_tp": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def train_dytective_pipeline():
    print("=" * 72)
    print("  1. DYTECTIVE REAL-DATA BENCHMARK (n = 5,039: Desktop + Tablet)")
    print("=" * 72)

    d_desk = pd.read_csv(os.path.join(DATA_DIR, "Dyt-desktop.csv"), sep=";")
    d_desk["is_tablet"] = 0
    d_tab = pd.read_csv(os.path.join(DATA_DIR, "Dyt-tablet.csv"), sep=";")
    d_tab["is_tablet"] = 1

    df = pd.concat([d_desk, d_tab], ignore_index=True)
    y = (df["Dyslexia"] == "Yes").astype(int)
    X = build_dytective_features(df)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=42
    )
    print(f"Total samples: {len(df)} | Train: {len(X_train)} | Held-Out Test: {len(X_test)} | Positive prevalence: {y.mean():.4f}")

    models = {
        "LogisticRegression": make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42),
        ),
        "RandomForest": make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestClassifier(
                n_estimators=250, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1
            ),
        ),
        "ExtraTrees": make_pipeline(
            SimpleImputer(strategy="median"),
            ExtraTreesClassifier(
                n_estimators=250, max_depth=12, class_weight="balanced", random_state=42, n_jobs=-1
            ),
        ),
        "HistGradientBoosting": HistGradientBoostingClassifier(
            max_iter=200, max_depth=5, learning_rate=0.05, class_weight="balanced", random_state=42
        ),
    }

    cv = StratifiedKFold(n_splits=10, shuffle=True, random_state=42)
    results = {}
    roc_curves = {}
    best_model = None
    best_probs = None
    best_th = 0.5

    for name, model in models.items():
        # Out-of-fold CV probabilities (strictly leak-free threshold selection on train only)
        oof_prob = cross_val_predict(model, X_train, y_train, cv=cv, method="predict_proba")[:, 1]
        fpr, tpr, ths = roc_curve(y_train, oof_prob)
        youden_th = float(ths[np.argmax(tpr - fpr)])

        model.fit(X_train, y_train)
        test_prob = model.predict_proba(X_test)[:, 1]

        m_default = compute_metrics(y_test, test_prob, threshold=0.50)
        m_youden = compute_metrics(y_test, test_prob, threshold=youden_th)

        fpr_te, tpr_te, _ = roc_curve(y_test, test_prob)
        roc_curves[name] = (fpr_te, tpr_te, m_default["roc_auc"])

        results[name] = {
            "cv_roc_auc": round(float(roc_auc_score(y_train, oof_prob)), 4),
            "holdout_default_0_50": m_default,
            "holdout_youden_screening": m_youden,
        }
        print(
            f"  {name:20s} | CV_AUC={results[name]['cv_roc_auc']:.4f} | "
            f"Test_AUC={m_default['roc_auc']:.4f} | "
            f"Acc@0.5={m_default['accuracy']:.4f} | "
            f"Youden(th={youden_th:.2f}): Sens={m_youden['sensitivity_recall']:.4f}, "
            f"Spec={m_youden['specificity']:.4f}, BalAcc={m_youden['balanced_accuracy']:.4f}"
        )

        if name == "HistGradientBoosting":
            best_model = model
            best_probs = test_prob
            best_th = youden_th

    # -------------------------------------------------------------------------
    # Ablation Study (Evaluating Contribution of Each Cognitive Modality)
    # -------------------------------------------------------------------------
    print("\n--- Modality Ablation Study (HistGradientBoosting, 80/20 Holdout) ---")
    demo_cols = ["age", "native_lang", "other_lang", "is_tablet"]
    vis_cols = [f"{p}{i}" for i in range(1, 13) for p in ["Clicks", "Hits", "Misses", "Accuracy", "Missrate"]] + [
        "vis_accuracy", "vis_missrate", "vis_hits_sum", "vis_misses_sum"
    ]
    phon_cols = [f"{p}{i}" for i in range(13, 23) for p in ["Clicks", "Hits", "Misses", "Accuracy", "Missrate"]] + [
        "phon_accuracy", "phon_missrate", "phon_hits_sum", "phon_misses_sum"
    ]
    seq_cols = [f"{p}{i}" for i in range(23, 33) for p in ["Clicks", "Hits", "Misses", "Accuracy", "Missrate"]] + [
        "seq_accuracy", "seq_missrate", "seq_hits_sum", "seq_misses_sum"
    ]

    ablation_configs = {
        "Demographics Only": demo_cols,
        "Visual Discrimination Only": demo_cols + vis_cols,
        "Phonological Decoding Only": demo_cols + phon_cols,
        "Sequential Fluency Only": demo_cols + seq_cols,
        "Full Multimodal Fusion": list(X.columns),
    }

    ablation_results = {}
    for cfg_name, cols in ablation_configs.items():
        m_ab = HistGradientBoostingClassifier(
            max_iter=200, max_depth=5, learning_rate=0.05, class_weight="balanced", random_state=42
        )
        oof_ab = cross_val_predict(m_ab, X_train[cols], y_train, cv=5, method="predict_proba")[:, 1]
        fpr_ab, tpr_ab, ths_ab = roc_curve(y_train, oof_ab)
        th_ab = float(ths_ab[np.argmax(tpr_ab - fpr_ab)])
        m_ab.fit(X_train[cols], y_train)
        prob_ab = m_ab.predict_proba(X_test[cols])[:, 1]
        met_ab = compute_metrics(y_test, prob_ab, threshold=th_ab)
        ablation_results[cfg_name] = {
            "n_features": len(cols),
            "cv_roc_auc": round(float(roc_auc_score(y_train, oof_ab)), 4),
            "test_roc_auc": met_ab["roc_auc"],
            "balanced_accuracy": met_ab["balanced_accuracy"],
            "sensitivity": met_ab["sensitivity_recall"],
            "specificity": met_ab["specificity"],
        }
        print(
            f"  {cfg_name:28s} (d={len(cols):3d}) | Test_AUC={met_ab['roc_auc']:.4f} | "
            f"BalAcc={met_ab['balanced_accuracy']:.4f} | Sens={met_ab['sensitivity_recall']:.4f}"
        )

    # -------------------------------------------------------------------------
    # TreeSHAP Global & Local Explainability on Held-Out Test Cohort
    # -------------------------------------------------------------------------
    print("\n--- Computing TreeSHAP Explanations (Held-out Test Set, n=1008) ---")
    explainer = shap.TreeExplainer(best_model)
    shap_vals = explainer.shap_values(X_test)
    mean_abs_shap = np.abs(shap_vals).mean(axis=0)
    shap_ranking = sorted(
        [(col, round(float(val), 5)) for col, val in zip(X.columns, mean_abs_shap)],
        key=lambda x: x[1],
        reverse=True,
    )
    print("Top 10 Global TreeSHAP Drivers:")
    for feat, val in shap_ranking[:10]:
        print(f"  {feat:20s}: mean(|SHAP|) = {val:.5f}")

    # Domain-grouped SHAP importance aggregation
    domain_shap = {
        "Visual-Spatial & Reversals": float(sum(v for k, v in shap_ranking if k in vis_cols)),
        "Phonological Decoding": float(sum(v for k, v in shap_ranking if k in phon_cols)),
        "Sequential Fluency & Memory": float(sum(v for k, v in shap_ranking if k in seq_cols)),
        "Global Efficiency & Demographics": float(
            sum(v for k, v in shap_ranking if k in demo_cols + ["global_accuracy", "global_missrate", "hit_efficiency"])
        ),
    }
    total_dom = sum(domain_shap.values()) or 1.0
    domain_shap_pct = {k: round((v / total_dom) * 100, 2) for k, v in domain_shap.items()}

    # -------------------------------------------------------------------------
    # Transferable 12-Feature Domain Model (for Node.js in-process mlEngine.js)
    # -------------------------------------------------------------------------
    domain_12_cols = [
        "age", "native_lang", "other_lang", "is_tablet",
        "vis_accuracy", "vis_missrate",
        "phon_accuracy", "phon_missrate",
        "seq_accuracy", "seq_missrate",
        "global_accuracy", "hit_efficiency",
    ]
    dom_imputer = SimpleImputer(strategy="median")
    dom_scaler = StandardScaler()
    X_dom_tr = dom_scaler.fit_transform(dom_imputer.fit_transform(X_train[domain_12_cols]))
    X_dom_te = dom_scaler.transform(dom_imputer.transform(X_test[domain_12_cols]))

    dom_lr = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
    dom_lr.fit(X_dom_tr, y_train)
    dom_probs = dom_lr.predict_proba(X_dom_te)[:, 1]
    dom_rf = RandomForestClassifier(n_estimators=200, max_depth=8, class_weight="balanced", random_state=42, n_jobs=-1)
    dom_rf.fit(dom_imputer.transform(X_train[domain_12_cols]), y_train)
    dom_rf_probs = dom_rf.predict_proba(dom_imputer.transform(X_test[domain_12_cols]))[:, 1]

    dom_lr_metrics = compute_metrics(y_test, dom_probs, threshold=0.50)
    dom_rf_metrics = compute_metrics(y_test, dom_rf_probs, threshold=0.43)
    print(f"\nTransferable 12-Feature Domain LR Test AUC: {dom_lr_metrics['roc_auc']:.4f} | RF Test AUC: {dom_rf_metrics['roc_auc']:.4f}")

    # Savejoblib artifacts
    joblib.dump(best_model, os.path.join(ARTIFACTS_DIR, "dytective_histgb.joblib"))
    joblib.dump(
        {"imputer": dom_imputer, "scaler": dom_scaler, "lr": dom_lr, "rf": dom_rf, "features": domain_12_cols},
        os.path.join(ARTIFACTS_DIR, "dytective_domain_model.joblib"),
    )

    # -------------------------------------------------------------------------
    # Generate Publication-Grade Plots
    # -------------------------------------------------------------------------
    # 1. Confusion Matrix (Default 0.50 vs Calibrated Youden Screening Threshold)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    cm_def = np.array(results["HistGradientBoosting"]["holdout_default_0_50"]["confusion_matrix"])
    cm_you = np.array(results["HistGradientBoosting"]["holdout_youden_screening"]["confusion_matrix"])

    sns.heatmap(cm_def, annot=True, fmt="d", cmap="Blues", cbar=False, ax=axes[0],
                xticklabels=["Control", "At-Risk"], yticklabels=["Control", "At-Risk"])
    axes[0].set_title(f"HistGB Standard Threshold (tau=0.50)\nAcc={results['HistGradientBoosting']['holdout_default_0_50']['accuracy']:.1%}, Spec={results['HistGradientBoosting']['holdout_default_0_50']['specificity']:.1%}")
    axes[0].set_xlabel("Predicted Label")
    axes[0].set_ylabel("True Clinical Label")

    sns.heatmap(cm_you, annot=True, fmt="d", cmap="Teal" if "Teal" in plt.colormaps() else "YlGnBu", cbar=False, ax=axes[1],
                xticklabels=["Control", "At-Risk"], yticklabels=["Control", "At-Risk"])
    axes[1].set_title(f"HistGB Screening Threshold (tau={best_th:.2f})\nSens={results['HistGradientBoosting']['holdout_youden_screening']['sensitivity_recall']:.1%}, Spec={results['HistGradientBoosting']['holdout_youden_screening']['specificity']:.1%}")
    axes[1].set_xlabel("Predicted Label")
    axes[1].set_ylabel("True Clinical Label")
    plt.tight_layout()
    plt.savefig(os.path.join(FIGURES_DIR, "confusion_matrix_histgb.png"), dpi=220)
    plt.close()

    # 2. ROC Curves Comparison
    plt.figure(figsize=(6.5, 5))
    for name, (fpr_m, tpr_m, auc_m) in roc_curves.items():
        plt.plot(fpr_m, tpr_m, linewidth=2, label=f"{name} (AUC = {auc_m:.3f})")
    plt.plot([0, 1], [0, 1], "k--", alpha=0.5, label="Random Chance (AUC = 0.500)")
    plt.xlabel("False Positive Rate (1 - Specificity)")
    plt.ylabel("True Positive Rate (Sensitivity)")
    plt.title("ROC Curve Comparison on Held-Out Dytective Cohort (n = 1,008)")
    plt.legend(loc="lower right", frameon=True)
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGURES_DIR, "roc_comparison.png"), dpi=220)
    plt.close()

    # 3. Ablation Study Bar Chart
    plt.figure(figsize=(8, 4.5))
    ab_names = list(ablation_results.keys())
    ab_aucs = [ablation_results[k]["test_roc_auc"] for k in ab_names]
    ab_bal = [ablation_results[k]["balanced_accuracy"] for k in ab_names]
    x_pos = np.arange(len(ab_names))
    w = 0.36
    plt.bar(x_pos - w/2, ab_aucs, width=w, label="Held-Out ROC-AUC", color="#1E3A8A")
    plt.bar(x_pos + w/2, ab_bal, width=w, label="Balanced Accuracy", color="#0D9488")
    plt.xticks(x_pos, ab_names, rotation=15, ha="right", fontsize=8.5)
    plt.ylim(0.45, 0.92)
    plt.ylabel("Score")
    plt.title("Modality Ablation Study: Unimodal vs. Multimodal Fusion (n = 5,039)")
    plt.legend()
    plt.grid(axis="y", alpha=0.25)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGURES_DIR, "ablation_study.png"), dpi=220)
    plt.close()

    # 4. SHAP Top-15 Global Feature Importance
    plt.figure(figsize=(7.5, 5))
    top15 = shap_ranking[:15][::-1]
    plt.barh([t[0] for t in top15], [t[1] for t in top15], color="#4F46E5")
    plt.xlabel("Mean |SHAP Value| (Impact on Dyslexia Risk Log-Odds)")
    plt.title("TreeSHAP Global Feature Attribution Ranking (HistGradientBoosting)")
    plt.grid(axis="x", alpha=0.25)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGURES_DIR, "shap_summary.png"), dpi=220)
    plt.close()

    return {
        "dytective_cohort": {
            "total_samples": int(len(df)),
            "desktop_samples": int(len(d_desk)),
            "tablet_samples": int(len(d_tab)),
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "positive_prevalence": round(float(y.mean()), 4),
            "primary_model": "HistGradientBoostingClassifier (class_weight='balanced')",
            "optimal_screening_threshold": round(best_th, 4),
            "model_benchmarks": results,
            "ablation_study": ablation_results,
            "top_shap_features": shap_ranking[:15],
            "domain_shap_share_pct": domain_shap_pct,
            "all_features": list(X.columns),
        },
        "domain_12_model": {
            "features": domain_12_cols,
            "imputer_medians": dom_imputer.statistics_.tolist(),
            "scaler_mean": dom_scaler.mean_.tolist(),
            "scaler_scale": dom_scaler.scale_.tolist(),
            "lr_coef": dom_lr.coef_[0].tolist(),
            "lr_intercept": float(dom_lr.intercept_[0]),
            "rf_feature_importances": {
                col: round(float(imp), 4) for col, imp in zip(domain_12_cols, dom_rf.feature_importances_)
            },
            "lr_metrics": dom_lr_metrics,
            "rf_metrics": dom_rf_metrics,
        },
    }


def train_dgames_pipeline():
    print("\n" + "=" * 72)
    print("  2. DGAMES SENSORIMOTOR MODEL (n = 137 children, real dataset)")
    print("=" * 72)
    df = pd.read_csv(os.path.join(DATA_DIR, "dataset_dgames.csv"), sep=";")
    y = df["diagnosed"].astype(int)

    # 4 language-independent sensorimotor features (aligned with app.py contract)
    X4 = pd.DataFrame({
        "mus_hits_0": pd.to_numeric(df["mus_sumhits_0"], errors="coerce").fillna(0),
        "mus_misses_0": pd.to_numeric(df["mus_summisses_0"], errors="coerce").fillna(0),
        "vis_hits_1_4": pd.to_numeric(df["vis_hits_1_4"], errors="coerce").fillna(0),
        "vis_misses_1_4": pd.to_numeric(df["vis_misses_1_4"], errors="coerce").fillna(0),
    })

    scaler = StandardScaler()
    X4_scaled = scaler.fit_transform(X4)

    rf = RandomForestClassifier(
        n_estimators=200, max_depth=4, min_samples_leaf=3, class_weight="balanced", random_state=42
    )
    cv = StratifiedKFold(n_splits=10, shuffle=True, random_state=42)
    oof_prob = cross_val_predict(
        make_pipeline(StandardScaler(), RandomForestClassifier(
            n_estimators=200, max_depth=4, min_samples_leaf=3, class_weight="balanced", random_state=42
        )),
        X4,
        y,
        cv=cv,
        method="predict_proba",
    )[:, 1]
    dgames_metrics = compute_metrics(y, oof_prob, threshold=0.50)

    rf.fit(X4_scaled, y)
    joblib.dump(rf, os.path.join(ROOT_DIR, "dyslexia_model.pkl"))
    joblib.dump(scaler, os.path.join(ROOT_DIR, "feature_scaler.pkl"))

    print(f"DGames Cohort: n={len(df)} (Diagnosed={int(y.sum())}, Control={int((1-y).sum())})")
    print(f"Real Scaler Mean : {np.round(scaler.mean_, 4).tolist()}")
    print(f"Real Scaler Scale: {np.round(scaler.scale_, 4).tolist()}")
    print(f"10-Fold CV AUC={dgames_metrics['roc_auc']:.4f} | Acc={dgames_metrics['accuracy']:.4f} | CM={dgames_metrics['confusion_matrix']}")
    print("✓ Exported real-data dyslexia_model.pkl and feature_scaler.pkl to repository root.")

    return {
        "cohort_size": int(len(df)),
        "diagnosed_count": int(y.sum()),
        "control_count": int((1 - y).sum()),
        "features": list(X4.columns),
        "scaler_mean": scaler.mean_.tolist(),
        "scaler_scale": scaler.scale_.tolist(),
        "cv_10fold_metrics": dgames_metrics,
    }


def main():
    dyt_summary = train_dytective_pipeline()
    dgames_summary = train_dgames_pipeline()

    bundle = {
        "version": "3.0.0-real-data",
        "methodology": "Real-Data Empirical Screening (Dytective n=5,039 + DGames n=137) with TreeSHAP",
        "trainedDate": "2026-12-04T21:25:00Z",
        "dytective": dyt_summary["dytective_cohort"],
        "domainModel": dyt_summary["domain_12_model"],
        "dgamesModel": dgames_summary,
    }

    for out_path in [
        os.path.join(ARTIFACTS_DIR, "trained_model.json"),
        os.path.join(BACKEND_MODEL_DIR, "trained_model.json"),
    ]:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(bundle, f, indent=2)

    print(f"\n✓ All real-data models, TreeSHAP summaries, figures, and JSON bundles exported successfully.")


if __name__ == "__main__":
    main()
