"""Backend MLP NumPy dengan dukungan Dropout, Adam, bobot kelas, dan early stopping."""
import copy
import time
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.metrics import log_loss, f1_score
from sklearn.pipeline import Pipeline
from src.common import TARGET, make_preprocessor
from src.train_baseline import metrics


class DropoutMLP(BaseEstimator, ClassifierMixin):
    """Two-hidden-layer MLP biner (ReLU + Inverted Dropout + Adam + L2)."""

    def __init__(self, hidden_units=32, learning_rate=1e-3, dropout=0.0,
                 batch_size=128, alpha=1e-4, max_epochs=150, patience=20, seed=42):
        self.hidden_units = int(hidden_units)
        self.learning_rate = float(learning_rate)
        self.dropout = float(dropout)
        self.batch_size = int(batch_size)
        self.alpha = float(alpha)
        self.max_epochs = int(max_epochs)
        self.patience = int(patience)
        self.seed = int(seed)
        self.params_ = None
        self.parameter_count_ = 0

    def _init_params(self, input_dim, rng):
        h1 = self.hidden_units
        h2 = max(8, h1 // 2)
        dims = [input_dim, h1, h2, 1]
        params = {}
        for i in range(1, len(dims)):
            scale = np.sqrt(2.0 / dims[i - 1]) if i < len(dims) - 1 else np.sqrt(1.0 / dims[i - 1])
            params[f'W{i}'] = rng.normal(0.0, scale, size=(dims[i - 1], dims[i])).astype(np.float64)
            params[f'b{i}'] = np.zeros((1, dims[i]), dtype=np.float64)
        self.parameter_count_ = sum(v.size for v in params.values())
        return params

    @staticmethod
    def _sigmoid(z):
        z = np.clip(z, -30.0, 30.0)
        return 1.0 / (1.0 + np.exp(-z))

    def _forward(self, X, params, rng=None, training=False):
        a1_pre = X @ params['W1'] + params['b1']
        a1 = np.maximum(0.0, a1_pre)
        m1 = None
        if training and self.dropout > 0.0:
            keep = 1.0 - self.dropout
            m1 = (rng.random(a1.shape) < keep).astype(np.float64) / keep
            a1 = a1 * m1

        a2_pre = a1 @ params['W2'] + params['b2']
        a2 = np.maximum(0.0, a2_pre)
        m2 = None
        if training and self.dropout > 0.0:
            keep = 1.0 - self.dropout
            m2 = (rng.random(a2.shape) < keep).astype(np.float64) / keep
            a2 = a2 * m2

        z3 = a2 @ params['W3'] + params['b3']
        p = self._sigmoid(z3)
        return p, (X, a1_pre, a1, m1, a2_pre, a2, m2)

    def fit(self, X, y, X_val, y_val, sample_weight=None):
        rng = np.random.default_rng(self.seed)
        X = np.asarray(X, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64).reshape(-1, 1)
        X_val = np.asarray(X_val, dtype=np.float64)
        y_val_arr = np.asarray(y_val, dtype=np.int64)
        if sample_weight is None:
            w = np.ones((len(X), 1), dtype=np.float64)
        else:
            w = np.asarray(sample_weight, dtype=np.float64).reshape(-1, 1)

        params = self._init_params(X.shape[1], rng)
        m_adam = {k: np.zeros_like(v) for k, v in params.items()}
        v_adam = {k: np.zeros_like(v) for k, v in params.items()}
        beta1, beta2, eps = 0.9, 0.999, 1e-8
        step = 0

        best_loss = float('inf')
        best_params = None
        best_epoch = 0
        stale = 0
        history = []
        n = len(X)

        for epoch in range(1, self.max_epochs + 1):
            perm = rng.permutation(n)
            for start in range(0, n, self.batch_size):
                idx = perm[start:start + self.batch_size]
                xb, yb, wb = X[idx], y[idx], w[idx]
                p, cache = self._forward(xb, params, rng=rng, training=True)
                xc, a1_pre, a1, m1, a2_pre, a2, m2 = cache
                bs = float(np.sum(wb))

                dz3 = (p - yb) * wb / bs
                grads = {}
                grads['W3'] = a2.T @ dz3 + self.alpha * params['W3']
                grads['b3'] = np.sum(dz3, axis=0, keepdims=True)

                da2 = dz3 @ params['W3'].T
                if m2 is not None:
                    da2 = da2 * m2
                dz2 = da2 * (a2_pre > 0.0)
                grads['W2'] = a1.T @ dz2 + self.alpha * params['W2']
                grads['b2'] = np.sum(dz2, axis=0, keepdims=True)

                da1 = dz2 @ params['W2'].T
                if m1 is not None:
                    da1 = da1 * m1
                dz1 = da1 * (a1_pre > 0.0)
                grads['W1'] = xc.T @ dz1 + self.alpha * params['W1']
                grads['b1'] = np.sum(dz1, axis=0, keepdims=True)

                step += 1
                bc1 = 1.0 - beta1 ** step
                bc2 = 1.0 - beta2 ** step
                for k in params:
                    m_adam[k] = beta1 * m_adam[k] + (1.0 - beta1) * grads[k]
                    v_adam[k] = beta2 * v_adam[k] + (1.0 - beta2) * (grads[k] ** 2)
                    m_hat = m_adam[k] / bc1
                    v_hat = v_adam[k] / bc2
                    params[k] -= self.learning_rate * m_hat / (np.sqrt(v_hat) + eps)

            pt = self._forward(X, params, training=False)[0].ravel()
            pv = self._forward(X_val, params, training=False)[0].ravel()
            val_loss = float(log_loss(y_val_arr, np.clip(pv, 1e-7, 1.0 - 1e-7)))
            train_loss = float(log_loss(y.ravel().astype(int), np.clip(pt, 1e-7, 1.0 - 1e-7)))
            history.append({
                'epoch': epoch,
                'train_log_loss': train_loss,
                'validation_log_loss': val_loss,
                'validation_f1': float(f1_score(y_val_arr, pv >= 0.5, zero_division=0)),
            })
            if val_loss < best_loss - 1e-5:
                best_loss = val_loss
                best_params = copy.deepcopy(params)
                best_epoch = epoch
                stale = 0
            else:
                stale += 1
            if stale >= self.patience:
                break

        self.params_ = best_params if best_params is not None else params
        self.classes_ = np.array([0, 1])
        return history, best_epoch

    def predict_proba(self, X):
        X = np.asarray(X, dtype=np.float64)
        p1 = self._forward(X, self.params_, training=False)[0].ravel()
        p1 = np.clip(p1, 1e-7, 1.0 - 1e-7)
        return np.column_stack([1.0 - p1, p1])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


def fit_dropout_mlp(train, val, features, seed, hidden_units=32, learning_rate=1e-3,
                    dropout=0.0, batch_size=128, alpha=1e-4):
    """Latih DropoutMLP berbobot kelas dan kembalikan pipeline + metrik validasi."""
    start = time.perf_counter()
    pre = make_preprocessor(features)
    x_tr = pre.fit_transform(train[features])
    x_va = pre.transform(val[features])
    y_tr = train[TARGET].to_numpy()
    y_va = val[TARGET].to_numpy()

    counts = np.bincount(y_tr)
    weights = len(y_tr) / (2.0 * counts[y_tr])

    model = DropoutMLP(
        hidden_units=hidden_units,
        learning_rate=learning_rate,
        dropout=dropout,
        batch_size=batch_size,
        alpha=alpha,
        seed=seed,
    )
    history, best_epoch = model.fit(x_tr, y_tr, x_va, y_va, sample_weight=weights)
    pipeline = Pipeline([('preprocess', pre), ('nn', model)])
    prob = pipeline.predict_proba(val[features])[:, 1]
    elapsed = time.perf_counter() - start
    result = {
        'model': 'DropoutMLP (class-weighted)',
        'seed': int(seed),
        'threshold': 0.5,
        'hidden_layers': [int(hidden_units), max(8, int(hidden_units) // 2)],
        'learning_rate': float(learning_rate),
        'dropout': float(dropout),
        'batch_size': int(batch_size),
        'input_dimension': int(x_tr.shape[1]),
        'parameter_count': int(model.parameter_count_),
        'epochs_run': len(history),
        'best_epoch': int(best_epoch),
        'fit_seconds': elapsed,
        'features': list(features),
        'validation': metrics(y_va, prob),
    }
    return pipeline, prob, history, result
