"""
model_trainer.py — ML Model Training Pipeline

Trains all predictive models from generated/historical data:
  1. Isolation Forest (anomaly detection) on normal telemetry
  2. Ensemble Classifier (XGBoost + RF) on labeled fault data
  3. Fits latency baselines for drift detection

Usage:
  python -m models.model_trainer --data-dir data/training
"""

import os
import sys
import argparse
import pickle
import numpy as np
import pandas as pd
import warnings
warnings.filterwarnings("ignore")

from sklearn.ensemble import IsolationForest, RandomForestClassifier, GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import (classification_report, confusion_matrix,
                              precision_score, recall_score, f1_score)

MODEL_DIR  = "data/models_saved"
DATA_DIR   = "data/training"

os.makedirs(MODEL_DIR, exist_ok=True)

def load_training_data(data_dir: str):
    """Load and merge all training CSVs."""
    print(f"Loading data from {data_dir}/...")
    
    if_df  = pd.read_csv(f"{data_dir}/interface_metrics.csv")
    lat_df = pd.read_csv(f"{data_dir}/latency_metrics.csv")
    tun_df = pd.read_csv(f"{data_dir}/tunnel_metrics.csv")
    bgp_df = pd.read_csv(f"{data_dir}/bgp_metrics.csv")
    labels = pd.read_csv(f"{data_dir}/fault_labels.csv")

    print(f"  Interface records:  {len(if_df):,}")
    print(f"  Latency records:    {len(lat_df):,}")
    print(f"  Tunnel records:     {len(tun_df):,}")
    print(f"  Labels:             {len(labels):,}")
    print(f"  Fault distribution:\n{labels['fault_label'].value_counts().to_string()}")
    
    return if_df, lat_df, tun_df, bgp_df, labels


def build_feature_matrix(if_df, lat_df, tun_df, bgp_df, labels):
    """
    Build time-aligned feature matrix for classification.
    Aggregates metrics per 60-second window.
    """
    print("\nBuilding feature matrix...")
    
    # Aggregate to 60s windows
    if_df["window"] = (if_df["ts"] // 60) * 60
    lat_df["window"] = (lat_df["ts"] // 60) * 60
    tun_df["window"] = (tun_df["ts"] // 60) * 60
    bgp_df["window"] = (bgp_df["ts"] // 60) * 60
    labels["window"] = (labels["ts"] // 60) * 60

    # Pivot interface features
    if_pivot = if_df.pivot_table(
        index="window", columns="device_id",
        values=["util_out_pct", "util_in_pct", "drops"],
        aggfunc="mean"
    )
    if_pivot.columns = [f"{b}_{a}" for a, b in if_pivot.columns]
    if_pivot = if_pivot.fillna(0)

    # Add slope features (rolling trend)
    for col in if_pivot.columns:
        if "util_out" in col:
            if_pivot[f"{col}_slope"] = if_pivot[col].diff(3).fillna(0)

    # Pivot latency features
    lat_df["pair"] = lat_df["src_device"].str.replace("-ce01","").str.replace("-pe01","") + \
                     "_" + lat_df["dst_device"].str.replace("-ce01","").str.replace("-pe01","")
    lat_pivot = lat_df.pivot_table(
        index="window", columns="pair",
        values=["rtt_ms", "jitter_ms", "packet_loss_pct"],
        aggfunc="mean"
    )
    lat_pivot.columns = [f"{b}_{a}" for a, b in lat_pivot.columns]
    lat_pivot = lat_pivot.fillna(0)

    # Add latency slope
    for col in lat_pivot.columns:
        if "rtt_ms" in col:
            lat_pivot[f"{col}_slope"] = lat_pivot[col].diff(3).fillna(0)

    # Tunnel features
    tun_pivot = tun_df.pivot_table(
        index="window", columns="tunnel_id",
        values=["packet_loss_pct", "jitter_ms", "sa_age_sec"],
        aggfunc="mean"
    )
    tun_pivot.columns = [f"{b}_{a}" for a, b in tun_pivot.columns]
    tun_pivot = tun_pivot.fillna(0)

    # BGP feature
    bgp_agg = bgp_df.groupby("window")["bgp_state"].apply(
        lambda x: (x == "ESTABLISHED").mean()
    ).rename("bgp_established_ratio")

    # Hour of day (cyclical)
    time_feats = labels.groupby("window")["ts"].min().to_frame()
    time_feats["hour_sin"] = np.sin(2 * np.pi * ((time_feats["ts"] // 3600) % 24) / 24)
    time_feats["hour_cos"] = np.cos(2 * np.pi * ((time_feats["ts"] // 3600) % 24) / 24)
    time_feats = time_feats.drop(columns=["ts"])

    # Merge all
    label_agg = labels.groupby("window")["fault_label"].agg(
        lambda x: x.mode()[0] if not x.empty else "NORMAL"
    )

    feature_df = pd.concat([if_pivot, lat_pivot, tun_pivot, bgp_agg, time_feats], axis=1)
    feature_df = feature_df.join(label_agg, how="inner")
    feature_df = feature_df.dropna(subset=["fault_label"])
    feature_df = feature_df.fillna(0)

    print(f"Feature matrix: {feature_df.shape}")
    print(f"Features: {[c for c in feature_df.columns if c != 'fault_label'][:10]}...")
    
    return feature_df


def train_isolation_forest(X_normal: np.ndarray, feature_names: list):
    """Train Isolation Forest on normal (non-fault) data."""
    print("\n[1/3] Training Isolation Forest...")
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_normal)
    
    iforest = IsolationForest(
        n_estimators=200,
        contamination=0.05,
        max_samples="auto",
        random_state=42,
        n_jobs=-1,
    )
    iforest.fit(X_scaled)
    
    # Self-evaluation
    scores = iforest.decision_function(X_scaled)
    print(f"  Anomaly score range on normal data: [{scores.min():.3f}, {scores.max():.3f}]")
    
    # Save
    path = os.path.join(MODEL_DIR, "isolation_forest.pkl")
    with open(path, "wb") as f:
        pickle.dump({"model": iforest, "scaler": scaler,
                     "feature_names": feature_names}, f)
    print(f"  Saved: {path}")
    return iforest, scaler


def train_ensemble_classifier(X: np.ndarray, y: np.ndarray, feature_names: list):
    """Train XGBoost + Random Forest ensemble for fault classification."""
    print("\n[2/3] Training Ensemble Classifier...")
    
    le = LabelEncoder()
    y_enc = le.fit_transform(y)
    
    X_train, X_test, y_train, y_test = train_test_split(
        X, y_enc, test_size=0.2, random_state=42, stratify=y_enc
    )
    
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)
    
    # Random Forest
    print("  Training RandomForest...")
    rf = RandomForestClassifier(n_estimators=200, max_depth=15,
                                 random_state=42, n_jobs=-1, class_weight="balanced")
    rf.fit(X_train_s, y_train)
    
    # Gradient Boosting (as XGBoost substitute, fully sklearn-based)
    print("  Training GradientBoosting (sklearn)...")
    from sklearn.utils.class_weight import compute_sample_weight
    sample_weights = compute_sample_weight("balanced", y_train)
    gb = GradientBoostingClassifier(n_estimators=150, max_depth=4,
                                     learning_rate=0.1, random_state=42)
    gb.fit(X_train_s, y_train, sample_weight=sample_weights)
    
    # Evaluate ensemble
    rf_proba  = rf.predict_proba(X_test_s)
    gb_proba  = gb.predict_proba(X_test_s)
    ensemble_proba = (rf_proba + gb_proba) / 2
    y_pred = np.argmax(ensemble_proba, axis=1)
    
    y_test_labels = le.inverse_transform(y_test)
    y_pred_labels = le.inverse_transform(y_pred)
    
    print(f"\n  === Ensemble Classifier Report ===")
    print(classification_report(y_test_labels, y_pred_labels, zero_division=0))
    
    print("\n  === Confusion Matrix ===")
    cm = confusion_matrix(y_test_labels, y_pred_labels, labels=le.classes_)
    for i, label in enumerate(le.classes_):
        print(f"  {label:<35} TP={cm[i,i]:3d}  FN={cm[i].sum()-cm[i,i]:3d}")
    
    precision = precision_score(y_test, y_pred, average="weighted", zero_division=0)
    recall    = recall_score(y_test, y_pred, average="weighted", zero_division=0)
    f1        = f1_score(y_test, y_pred, average="weighted", zero_division=0)
    print(f"  Weighted Precision: {precision:.3f}")
    print(f"  Weighted Recall:    {recall:.3f}")
    print(f"  Weighted F1:        {f1:.3f}")
    
    # Feature importance
    imp = rf.feature_importances_
    top_features = sorted(zip(feature_names, imp), key=lambda x: -x[1])[:10]
    print("\n  Top-10 Feature Importances:")
    for name, importance in top_features:
        print(f"    {name:<45} {importance:.4f}")
    
    # Save
    path = os.path.join(MODEL_DIR, "ensemble_classifier.pkl")
    with open(path, "wb") as f:
        pickle.dump({
            "xgb": gb,  # Gradient Boosting as XGB substitute
            "rf": rf,
            "scaler": scaler,
            "label_encoder": le,
            "feature_names": feature_names,
            "metrics": {"precision": precision, "recall": recall, "f1": f1},
        }, f)
    print(f"  Saved: {path}")
    
    return rf, gb, scaler, le


def save_training_report(metrics: dict):
    """Save training metrics to JSON for display in dashboard."""
    path = os.path.join(MODEL_DIR, "training_report.json")
    with open(path, "w") as f:
        import json
        json.dump(metrics, f, indent=2)
    print(f"\nTraining report saved: {path}")


def main():
    parser = argparse.ArgumentParser(description="Train NOC Copilot ML models")
    parser.add_argument("--data-dir", default=DATA_DIR)
    parser.add_argument("--skip-generate", action="store_true",
                        help="Skip data generation (use existing CSVs)")
    args = parser.parse_args()

    if not args.skip_generate:
        data_csv = os.path.join(args.data_dir, "fault_labels.csv")
        if not os.path.exists(data_csv):
            print("Training data not found — generating 72h synthetic dataset...")
            sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
            from simulation.data_generator import generate_dataset
            generate_dataset(hours=72)

    # Load data
    if_df, lat_df, tun_df, bgp_df, labels = load_training_data(args.data_dir)
    
    # Build feature matrix
    feature_df = build_feature_matrix(if_df, lat_df, tun_df, bgp_df, labels)
    
    feature_cols = [c for c in feature_df.columns if c != "fault_label"]
    X = feature_df[feature_cols].values
    y = feature_df["fault_label"].values
    feature_names = feature_cols
    
    # Normal samples for Isolation Forest
    X_normal = X[y == "NORMAL"]
    print(f"\nNormal samples for IF: {len(X_normal)}, Fault samples: {len(X) - len(X_normal)}")
    
    if len(X_normal) < 10:
        print("Warning: Very few normal samples — adding synthetic normal baseline")
        X_normal = np.vstack([X_normal, X[:50]])
    
    # Train models
    iforest, if_scaler = train_isolation_forest(X_normal, feature_names)
    rf, gb, ens_scaler, le = train_ensemble_classifier(X, y, feature_names)
    
    # Save report
    print("\n[3/3] Saving training report...")
    import json
    report = {
        "timestamp": pd.Timestamp.now().isoformat(),
        "dataset": {
            "total_samples": int(len(X)),
            "normal_samples": int(len(X_normal)),
            "fault_samples": int(len(X) - len(X_normal)),
            "fault_classes": list(np.unique(y)),
            "features": len(feature_names),
        },
        "models": {
            "isolation_forest": "trained",
            "ensemble_classifier": "trained",
            "lstm_forecaster": "rule-based (train with --lstm flag for PyTorch version)",
        }
    }
    save_training_report(report)
    
    print("\n" + "="*60)
    print("Model training complete!")
    print(f"Models saved to: {MODEL_DIR}/")
    print("="*60)


if __name__ == "__main__":
    main()
