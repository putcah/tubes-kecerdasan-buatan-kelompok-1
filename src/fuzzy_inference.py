"""Sistem Inferensi Fuzzy Mamdani (W15) untuk prioritas perawatan mesin."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from src.common import ROOT, write_json


def _trapmf(x, a, b, c, d):
    x = np.asarray(x, dtype=np.float64)
    y = np.zeros_like(x)
    if b > a:
        mask = (x >= a) & (x < b)
        y[mask] = (x[mask] - a) / (b - a)
    else:
        y[x == a] = 1.0
    y[(x >= b) & (x <= c)] = 1.0
    if d > c:
        mask = (x > c) & (x <= d)
        y[mask] = (d - x[mask]) / (d - c)
    return np.clip(y, 0.0, 1.0)


def _trimf(x, a, b, c):
    return _trapmf(x, a, b, b, c)


UNIVERSE_OUT = np.linspace(0.0, 100.0, 501)

OUT_SETS = {
    'Normal': _trapmf(UNIVERSE_OUT, 0.0, 0.0, 18.0, 30.0),
    'Inspection': _trimf(UNIVERSE_OUT, 22.0, 40.0, 58.0),
    'Maintenance': _trimf(UNIVERSE_OUT, 50.0, 68.0, 84.0),
    'Critical': _trapmf(UNIVERSE_OUT, 75.0, 88.0, 100.0, 100.0),
}

RULES_DESCRIPTION = [
    ('Tinggi', 'Tinggi', 'Any', 'Critical'),
    ('Tinggi', 'Any', 'Tinggi', 'Critical'),
    ('Tinggi', 'Sedang', 'Any', 'Maintenance'),
    ('Tinggi', 'Any', 'Sedang', 'Maintenance'),
    ('Tinggi', 'Rendah', 'Rendah', 'Maintenance'),
    ('Sedang', 'Tinggi', 'Any', 'Maintenance'),
    ('Sedang', 'Any', 'Tinggi', 'Maintenance'),
    ('Sedang', 'Sedang', 'Sedang', 'Inspection'),
    ('Sedang', 'Sedang', 'Rendah', 'Inspection'),
    ('Sedang', 'Rendah', 'Sedang', 'Inspection'),
    ('Sedang', 'Rendah', 'Rendah', 'Inspection'),
    ('Rendah', 'Tinggi', 'Tinggi', 'Maintenance'),
    ('Rendah', 'Tinggi', 'Rendah/Sedang', 'Inspection'),
    ('Rendah', 'Rendah/Sedang', 'Tinggi', 'Inspection'),
    ('Rendah', 'Sedang', 'Sedang', 'Inspection'),
    ('Rendah', 'Rendah', 'Rendah', 'Normal'),
    ('Rendah', 'Rendah', 'Sedang', 'Normal'),
    ('Rendah', 'Sedang', 'Rendah', 'Normal'),
]


def fuzzify_inputs(probability, tool_wear, torque):
    p = float(np.clip(probability, 0.0, 1.0))
    w = float(np.clip(tool_wear, 0.0, 260.0))
    t = float(np.clip(torque, 0.0, 80.0))

    mu_p = {
        'Rendah': float(_trapmf([p], 0.0, 0.0, 0.25, 0.45)[0]),
        'Sedang': float(_trimf([p], 0.30, 0.50, 0.70)[0]),
        'Tinggi': float(_trapmf([p], 0.55, 0.75, 1.0, 1.0)[0]),
    }
    mu_w = {
        'Rendah': float(_trapmf([w], 0.0, 0.0, 60.0, 110.0)[0]),
        'Sedang': float(_trimf([w], 80.0, 140.0, 190.0)[0]),
        'Tinggi': float(_trapmf([w], 160.0, 200.0, 260.0, 260.0)[0]),
    }
    mu_t = {
        'Rendah': float(_trapmf([t], 0.0, 0.0, 20.0, 32.0)[0]),
        'Sedang': float(_trimf([t], 25.0, 40.0, 55.0)[0]),
        'Tinggi': float(_trapmf([t], 48.0, 60.0, 80.0, 80.0)[0]),
    }
    return mu_p, mu_w, mu_t


def _label_from_score(score):
    if score < 30.0:
        return 'Normal'
    if score < 55.0:
        return 'Inspection'
    if score < 78.0:
        return 'Maintenance'
    return 'Critical'


def evaluate_fuzzy(probability, tool_wear, torque):
    """Hitung skor prioritas (0-100) dan kategori perawatan dengan Mamdani + Centroid."""
    mu_p, mu_w, mu_t = fuzzify_inputs(probability, tool_wear, torque)

    activations = {
        'Normal': max(
            min(mu_p['Rendah'], mu_w['Rendah'], mu_t['Rendah']),
            min(mu_p['Rendah'], mu_w['Rendah'], mu_t['Sedang']),
            min(mu_p['Rendah'], mu_w['Sedang'], mu_t['Rendah']),
        ),
        'Inspection': max(
            min(mu_p['Sedang'], mu_w['Sedang'], mu_t['Sedang']),
            min(mu_p['Sedang'], mu_w['Sedang'], mu_t['Rendah']),
            min(mu_p['Sedang'], mu_w['Rendah'], mu_t['Sedang']),
            min(mu_p['Sedang'], mu_w['Rendah'], mu_t['Rendah']),
            min(mu_p['Rendah'], mu_w['Tinggi'], max(mu_t['Rendah'], mu_t['Sedang'])),
            min(mu_p['Rendah'], max(mu_w['Rendah'], mu_w['Sedang']), mu_t['Tinggi']),
            min(mu_p['Rendah'], mu_w['Sedang'], mu_t['Sedang']),
        ),
        'Maintenance': max(
            min(mu_p['Tinggi'], mu_w['Sedang']),
            min(mu_p['Tinggi'], mu_t['Sedang']),
            min(mu_p['Tinggi'], mu_w['Rendah'], mu_t['Rendah']),
            min(mu_p['Sedang'], mu_w['Tinggi']),
            min(mu_p['Sedang'], mu_t['Tinggi']),
            min(mu_p['Rendah'], mu_w['Tinggi'], mu_t['Tinggi']),
        ),
        'Critical': max(
            min(mu_p['Tinggi'], mu_w['Tinggi']),
            min(mu_p['Tinggi'], mu_t['Tinggi']),
        ),
    }

    aggregated = np.zeros_like(UNIVERSE_OUT)
    for label, strength in activations.items():
        if strength > 0.0:
            aggregated = np.maximum(aggregated, np.minimum(strength, OUT_SETS[label]))

    denom = float(np.sum(aggregated))
    score = float(np.sum(UNIVERSE_OUT * aggregated) / denom) if denom > 1e-12 else 0.0
    category = _label_from_score(score)
    return {
        'priority_score': round(score, 2),
        'priority_label': category,
        'activations': {k: round(float(v), 4) for k, v in activations.items()},
        'membership_inputs': {
            'probability': {k: round(v, 4) for k, v in mu_p.items()},
            'tool_wear': {k: round(v, 4) for k, v in mu_w.items()},
            'torque': {k: round(v, 4) for k, v in mu_t.items()},
        },
        'aggregated': aggregated,
    }


def evaluate_batch_fuzzy(probabilities, tool_wears, torques):
    scores = []
    labels = []
    for p, w, t in zip(probabilities, tool_wears, torques):
        res = evaluate_fuzzy(p, w, t)
        scores.append(res['priority_score'])
        labels.append(res['priority_label'])
    return pd.DataFrame({'fuzzy_score': scores, 'maintenance_priority': labels})


def save_fuzzy_artifacts():
    out_dir = ROOT / 'W15' / 'hasil'
    out_dir.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(2, 2, figsize=(10, 6))
    xp = np.linspace(0, 1, 200)
    axes[0, 0].plot(xp, _trapmf(xp, 0, 0, 0.25, 0.45), label='Rendah')
    axes[0, 0].plot(xp, _trimf(xp, 0.30, 0.50, 0.70), label='Sedang')
    axes[0, 0].plot(xp, _trapmf(xp, 0.55, 0.75, 1.0, 1.0), label='Tinggi')
    axes[0, 0].set(title='Input 1: Probabilitas Failure', xlabel='Probabilitas', ylabel='Derajat keanggotaan')
    axes[0, 0].legend(fontsize=8)

    xw = np.linspace(0, 260, 260)
    axes[0, 1].plot(xw, _trapmf(xw, 0, 0, 60, 110), label='Rendah')
    axes[0, 1].plot(xw, _trimf(xw, 80, 140, 190), label='Sedang')
    axes[0, 1].plot(xw, _trapmf(xw, 160, 200, 260, 260), label='Tinggi')
    axes[0, 1].set(title='Input 2: Tool Wear [min]', xlabel='Menit', ylabel='Derajat keanggotaan')
    axes[0, 1].legend(fontsize=8)

    xt = np.linspace(0, 80, 200)
    axes[1, 0].plot(xt, _trapmf(xt, 0, 0, 20, 32), label='Rendah')
    axes[1, 0].plot(xt, _trimf(xt, 25, 40, 55), label='Sedang')
    axes[1, 0].plot(xt, _trapmf(xt, 48, 60, 80, 80), label='Tinggi')
    axes[1, 0].set(title='Input 3: Torque [Nm]', xlabel='Nm', ylabel='Derajat keanggotaan')
    axes[1, 0].legend(fontsize=8)

    for label in ['Normal', 'Inspection', 'Maintenance', 'Critical']:
        axes[1, 1].plot(UNIVERSE_OUT, OUT_SETS[label], label=label)
    axes[1, 1].set(title='Output: Prioritas Perawatan (Centroid)', xlabel='Skor Prioritas (0-100)', ylabel='Derajat keanggotaan')
    axes[1, 1].legend(fontsize=8)

    fig.tight_layout()
    fig.savefig(out_dir / 'membership_functions.png', dpi=160)
    plt.close(fig)

    write_json(out_dir / 'fuzzy_config.json', {
        'method': 'Mamdani',
        'and_operator': 'min',
        'aggregation': 'max',
        'defuzzification': 'centroid',
        'rules_count': len(RULES_DESCRIPTION),
        'thresholds': {'Normal': '< 30', 'Inspection': '30 - 54.99', 'Maintenance': '55 - 77.99', 'Critical': '>= 78'},
    })
    print('Artefak membership function Fuzzy tersimpan di W15/hasil/')


if __name__ == '__main__':
    save_fuzzy_artifacts()
