"""Klasifikasi tipe kegagalan spesifik (TWF, HDF, PWF, OSF, RNF) sebagai ekstensi model utama."""
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.utils.class_weight import compute_sample_weight
from src.common import FEATURES, ROOT, load_data, make_preprocessor, splits, write_json

FAILURE_TYPES = ['TWF', 'HDF', 'PWF', 'OSF', 'RNF']
FAILURE_LABELS = {
    'TWF': 'Tool Wear Failure (Keausan Pahat)',
    'HDF': 'Heat Dissipation Failure (Disipasi Panas)',
    'PWF': 'Power Failure (Kegagalan Daya)',
    'OSF': 'Overstrain Failure (Beban Berlebih)',
    'RNF': 'Random Failure (Kegagalan Acak)',
}
ARTIFACT_PATH = ROOT / 'artifacts' / 'failure_types.joblib'
SUMMARY_PATH = ROOT / 'artifacts' / 'failure_types_summary.json'


def train_failure_type_models(seed=42):
    """Melatih satu classifier MLP per tipe failure pada split train dengan sample_weight seimbang."""
    df = load_data()
    sp = splits(df)
    train_df, val_df = sp['train'], sp['validation']
    X_train, X_val = train_df[FEATURES], val_df[FEATURES]

    models = {}
    metrics = {}
    for ftype in FAILURE_TYPES:
        y_train = train_df[ftype].to_numpy().astype(int)
        y_val = val_df[ftype].to_numpy().astype(int)

        pre = make_preprocessor(FEATURES)
        clf = MLPClassifier(
            hidden_layer_sizes=(32, 16),
            activation='relu',
            alpha=1e-4,
            learning_rate_init=1e-3,
            max_iter=300,
            early_stopping=True,
            n_iter_no_change=15,
            random_state=seed,
        )
        pipe = Pipeline([('preprocess', pre), ('clf', clf)])
        sample_weight = compute_sample_weight(class_weight='balanced', y=y_train)
        pipe.fit(X_train, y_train, clf__sample_weight=sample_weight)

        val_prob = pipe.predict_proba(X_val)[:, 1]
        val_pred = (val_prob >= 0.5).astype(int)
        models[ftype] = pipe
        metrics[ftype] = {
            'label': FAILURE_LABELS[ftype],
            'train_positives': int(y_train.sum()),
            'val_positives': int(y_val.sum()),
            'val_precision': float(precision_score(y_val, val_pred, zero_division=0)),
            'val_recall': float(recall_score(y_val, val_pred, zero_division=0)),
            'val_f1': float(f1_score(y_val, val_pred, zero_division=0)),
        }

    bundle = {'models': models, 'metrics': metrics, 'features': FEATURES, 'failure_types': FAILURE_TYPES}
    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, ARTIFACT_PATH)
    write_json(SUMMARY_PATH, metrics)
    return bundle


def predict_failure_types(bundle, frame):
    """Mengembalikan DataFrame probabilitas dan prediksi biner untuk tiap tipe failure."""
    rows = {}
    for ftype, pipe in bundle['models'].items():
        prob = pipe.predict_proba(frame[FEATURES])[:, 1]
        rows[f'{ftype}_prob'] = prob
        rows[f'{ftype}_pred'] = (prob >= 0.5).astype(int)
    return pd.DataFrame(rows, index=frame.index)


if __name__ == '__main__':
    res = train_failure_type_models()
    for k, v in res['metrics'].items():
        print(f"{k}: train+={v['train_positives']}, val+={v['val_positives']}, F1={v['val_f1']:.4f}")
