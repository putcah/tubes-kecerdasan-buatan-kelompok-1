"""Jalankan eksperimen W14 (PSO + NN dan GA + PSO + NN) dengan python -m src.pso_optimization."""
import json
from time import perf_counter
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from src.common import FEATURES, ROOT, SHA256, TARGET, load_data, splits, write_json
from src.nn_dropout import fit_dropout_mlp

CONFIG = {
    'seeds': [11, 22, 33],
    'particles': 8,
    'iterations': 10,
    'w': 0.7,
    'c1': 1.5,
    'c2': 1.5,
    'batch_choices': [32, 64, 128],
    'bounds': {
        'log_lr': [-4.0, -2.0],
        'hidden_units': [16.0, 128.0],
        'dropout': [0.0, 0.5],
        'batch_idx': [0.0, 2.0],
    },
    'baseline_hyperparams': {
        'learning_rate': 1e-3,
        'hidden_units': 32,
        'dropout': 0.0,
        'batch_size': 128,
    },
}
METRICS = ['accuracy', 'precision', 'recall', 'f1', 'average_precision', 'roc_auc']


def decode_particle(vec):
    lo = [CONFIG['bounds'][k][0] for k in ['log_lr', 'hidden_units', 'dropout', 'batch_idx']]
    hi = [CONFIG['bounds'][k][1] for k in ['log_lr', 'hidden_units', 'dropout', 'batch_idx']]
    clipped = np.clip(vec, lo, hi)
    lr = float(10.0 ** clipped[0])
    hu = int(round(clipped[1]))
    do = float(round(clipped[2], 4))
    bs = int(CONFIG['batch_choices'][int(round(clipped[3]))])
    return {
        'learning_rate': lr,
        'hidden_units': hu,
        'dropout': do,
        'batch_size': bs,
    }, (round(clipped[0], 3), hu, round(do, 3), bs)


def run_pso(train, val, features, seed, label):
    rng = np.random.default_rng(seed)
    keys = ['log_lr', 'hidden_units', 'dropout', 'batch_idx']
    lo = np.array([CONFIG['bounds'][k][0] for k in keys], dtype=np.float64)
    hi = np.array([CONFIG['bounds'][k][1] for k in keys], dtype=np.float64)
    span = hi - lo

    n_particles = CONFIG['particles']
    pos = rng.uniform(lo, hi, size=(n_particles, len(keys)))
    vel = rng.uniform(-0.2 * span, 0.2 * span, size=(n_particles, len(keys)))

    pbest_pos = pos.copy()
    pbest_score = np.full(n_particles, -1.0, dtype=np.float64)
    gbest_pos = None
    gbest_score = -1.0
    gbest_bundle = None

    cache = {}
    convergence = []
    start = perf_counter()

    def evaluate(vec):
        hp, key = decode_particle(vec)
        if key not in cache:
            pipe, prob, _, meta = fit_dropout_mlp(
                train, val, features, seed,
                hidden_units=hp['hidden_units'],
                learning_rate=hp['learning_rate'],
                dropout=hp['dropout'],
                batch_size=hp['batch_size'],
            )
            score = meta['validation']['f1']
            cache[key] = (score, pipe, prob, meta)
        return cache[key]

    for it in range(1, CONFIG['iterations'] + 1):
        scores = []
        for i in range(n_particles):
            score, pipe, prob, meta = evaluate(pos[i])
            scores.append(score)
            if score > pbest_score[i]:
                pbest_score[i] = score
                pbest_pos[i] = pos[i].copy()
            if score > gbest_score:
                gbest_score = score
                gbest_pos = pos[i].copy()
                gbest_bundle = (pipe, prob, meta)

        g_hp, _ = decode_particle(gbest_pos)
        convergence.append({
            'model': label,
            'seed': seed,
            'iteration': it,
            'gbest_f1': float(gbest_score),
            'mean_f1': float(np.mean(scores)),
            'gbest_lr': g_hp['learning_rate'],
            'gbest_hidden_units': g_hp['hidden_units'],
            'gbest_dropout': g_hp['dropout'],
            'gbest_batch_size': g_hp['batch_size'],
            'unique_evaluations': len(cache),
        })

        if it == CONFIG['iterations']:
            break

        r1 = rng.random((n_particles, len(keys)))
        r2 = rng.random((n_particles, len(keys)))
        vel = (
            CONFIG['w'] * vel
            + CONFIG['c1'] * r1 * (pbest_pos - pos)
            + CONFIG['c2'] * r2 * (gbest_pos - pos)
        )
        vel = np.clip(vel, -0.35 * span, 0.35 * span)
        pos = np.clip(pos + vel, lo, hi)

    pipe, prob, meta = gbest_bundle
    meta['search_seconds'] = perf_counter() - start
    meta['unique_evaluations'] = len(cache)
    return pipe, prob, meta, convergence


def main():
    df = load_data()
    parts = splits(df)
    train, val = parts['train'], parts['validation']

    ga_summary = json.loads((ROOT / 'W13' / 'hasil' / 'summary.json').read_text(encoding='utf-8'))
    ga_features_by_seed = {int(r['seed']): r['ga']['features'] for r in ga_summary['runs']}

    out_dir = ROOT / 'W14' / 'hasil'
    out_dir.mkdir(parents=True, exist_ok=True)
    (ROOT / 'artifacts').mkdir(exist_ok=True)

    all_runs = []
    all_conv = []
    comparison_rows = []
    best_pipelines = {}

    for seed in CONFIG['seeds']:
        print(f'=== Seed {seed} ===')
        base_hp = CONFIG['baseline_hyperparams']
        ga_feats = ga_features_by_seed[seed]

        # A · Baseline NN (Dropout backend)
        p_a, _, _, m_a = fit_dropout_mlp(train, val, FEATURES, seed, **base_hp)
        # B · GA + NN (Dropout backend)
        p_b, _, _, m_b = fit_dropout_mlp(train, val, ga_feats, seed, **base_hp)
        # C · PSO + NN (6 fitur)
        p_c, _, m_c, conv_c = run_pso(train, val, FEATURES, seed, 'C · PSO + NN')
        # D · GA + PSO + NN (fitur GA)
        p_d, _, m_d, conv_d = run_pso(train, val, ga_feats, seed, 'D · GA + PSO + NN')

        all_conv.extend(conv_c)
        all_conv.extend(conv_d)

        models_seed = {
            'A · Baseline NN': (p_a, m_a),
            'B · GA + NN': (p_b, m_b),
            'C · PSO + NN': (p_c, m_c),
            'D · GA + PSO + NN': (p_d, m_d),
        }

        for name, (pipe, meta) in models_seed.items():
            comparison_rows.append({
                'model': name,
                'seed': seed,
                'feature_count': len(meta['features']),
                'hidden_units': meta['hidden_layers'][0],
                'learning_rate': meta['learning_rate'],
                'dropout': meta['dropout'],
                'batch_size': meta['batch_size'],
                'fit_seconds': meta['fit_seconds'],
                'search_seconds': meta.get('search_seconds', meta['fit_seconds']),
                **{k: meta['validation'][k] for k in METRICS},
            })
            prev = best_pipelines.get(name)
            if prev is None or meta['validation']['f1'] > prev['meta']['validation']['f1']:
                best_pipelines[name] = {'pipeline': pipe, 'meta': meta}

        all_runs.append({
            'seed': seed,
            'baseline': m_a,
            'ga_nn': m_b,
            'pso_nn': m_c,
            'ga_pso_nn': m_d,
        })
        print(
            f"  F1 val -> A:{m_a['validation']['f1']:.4f} | "
            f"B:{m_b['validation']['f1']:.4f} | "
            f"C:{m_c['validation']['f1']:.4f} | "
            f"D:{m_d['validation']['f1']:.4f}"
        )

    comp_df = pd.DataFrame(comparison_rows)
    comp_df.to_csv(out_dir / 'comparison.csv', index=False)

    conv_df = pd.DataFrame(all_conv)
    conv_df.to_csv(out_dir / 'convergence.csv', index=False)

    # Plot convergence
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, label in zip(axes, ['C · PSO + NN', 'D · GA + PSO + NN']):
        sub = conv_df[conv_df['model'] == label]
        for seed in CONFIG['seeds']:
            s_df = sub[sub['seed'] == seed]
            ax.plot(s_df['iteration'], s_df['gbest_f1'], marker='o', markersize=3, label=f'Seed {seed}')
        ax.set(xlabel='Iterasi PSO', ylabel='Global Best F1 (Validation)', title=label)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_dir / 'convergence.png', dpi=160)
    plt.close(fig)

    # Aggregate mean/std per model
    aggregate = {}
    for name in ['A · Baseline NN', 'B · GA + NN', 'C · PSO + NN', 'D · GA + PSO + NN']:
        sub = comp_df[comp_df['model'] == name]
        aggregate[name] = {
            col: {'mean': float(sub[col].mean()), 'std': float(sub[col].std(ddof=1))}
            for col in METRICS + ['feature_count', 'fit_seconds', 'search_seconds']
        }

    # Save best pipelines to artifacts/pso_mlp.joblib
    joblib.dump(best_pipelines, ROOT / 'artifacts' / 'pso_mlp.joblib')

    summary = {
        'dataset_sha256': SHA256,
        'config': CONFIG,
        'aggregate': aggregate,
        'selected_pso': best_pipelines['C · PSO + NN']['meta'],
        'selected_ga_pso': best_pipelines['D · GA + PSO + NN']['meta'],
        'runs': all_runs,
    }
    write_json(out_dir / 'summary.json', summary)
    print('Selesai W14 PSO! Tersimpan di W14/hasil/ dan artifacts/pso_mlp.joblib')


if __name__ == '__main__':
    main()
