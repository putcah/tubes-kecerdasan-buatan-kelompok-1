"""Evaluasi final pada test split (UDI 8001-10000) untuk keempat model dan integrasi Fuzzy."""
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from src.common import ROOT, TARGET, load_data, splits, write_json
from src.train_baseline import metrics
from src.fuzzy_inference import evaluate_batch_fuzzy


def main():
    df = load_data()
    test = splits(df)['test']
    y_test = test[TARGET].to_numpy()

    pipelines = joblib.load(ROOT / 'artifacts' / 'pso_mlp.joblib')
    order = ['A · Baseline NN', 'B · GA + NN', 'C · PSO + NN', 'D · GA + PSO + NN']

    rows = []
    details = {}
    best_name = None
    best_val_f1 = -1.0
    best_probs = None

    for name in order:
        entry = pipelines[name]
        pipe = entry['pipeline']
        meta = entry['meta']
        feats = meta['features']
        probs = pipe.predict_proba(test[feats])[:, 1]
        m = metrics(y_test, probs)
        rows.append({
            'Model': name,
            'Seed terbaik': meta['seed'],
            'Fitur': len(feats),
            'Hidden units': meta['hidden_layers'][0],
            'Learning rate': round(meta['learning_rate'], 6),
            'Dropout': meta['dropout'],
            'Batch size': meta['batch_size'],
            'Accuracy': round(m['accuracy'], 4),
            'Precision': round(m['precision'], 4),
            'Recall': round(m['recall'], 4),
            'F1': round(m['f1'], 4),
            'AP': round(m['average_precision'], 4),
            'ROC AUC': round(m['roc_auc'], 4),
        })
        details[name] = {
            'seed': meta['seed'],
            'features': feats,
            'hyperparameters': {
                'hidden_units': meta['hidden_layers'][0],
                'learning_rate': meta['learning_rate'],
                'dropout': meta['dropout'],
                'batch_size': meta['batch_size'],
            },
            'validation': meta['validation'],
            'test': m,
        }
        if meta['validation']['f1'] > best_val_f1:
            best_val_f1 = meta['validation']['f1']
            best_name = name
            best_probs = probs

    out_dir = ROOT / 'W15' / 'hasil'
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out_dir / 'test_comparison.csv', index=False)

    # Integrasi Fuzzy pada prediksi test dari model terbaik
    fuzzy_df = evaluate_batch_fuzzy(
        best_probs,
        test['Tool wear [min]'].to_numpy(),
        test['Torque [Nm]'].to_numpy(),
    )
    counts = fuzzy_df['maintenance_priority'].value_counts().reindex(
        ['Normal', 'Inspection', 'Maintenance', 'Critical'], fill_value=0
    )

    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    colors = ['#2e8b57', '#e6a817', '#e07b39', '#c0392b']
    bars = ax.bar(counts.index, counts.values, color=colors)
    ax.set(title=f'Distribusi Prioritas Perawatan Test Set ({best_name})',
           xlabel='Kategori Fuzzy', ylabel='Jumlah Pengamatan')
    for b in bars:
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 15,
                str(int(b.get_height())), ha='center', va='bottom', fontsize=9)
    fig.tight_layout()
    fig.savefig(out_dir / 'test_fuzzy_distribution.png', dpi=160)
    plt.close(fig)

    write_json(out_dir / 'test_evaluation.json', {
        'test_rows': len(test),
        'test_failures': int(y_test.sum()),
        'best_validation_model': best_name,
        'models': details,
        'fuzzy_test_distribution': {k: int(v) for k, v in counts.items()},
    })
    print(f'Evaluasi final test selesai! Model terbaik: {best_name}')


if __name__ == '__main__':
    main()
