import math
import json
import torch
import numpy as np
from pathlib import Path
from scripts.train_lstm import LSTMNet, generate_synthetic_disaster_trajectories

weights_path = Path("backend/app/modules/ml_intelligence/weights/lstm_forecaster_weights.pt")
metadata_path = Path("backend/app/modules/ml_intelligence/weights/lstm_forecaster_metadata.json")

with open(metadata_path, "r", encoding="utf-8") as f:
    meta = json.load(f)

mean_X = np.array(meta["feature_norm_mean"], dtype=np.float32)
std_X = np.array(meta["feature_norm_std"], dtype=np.float32)

state_dict = torch.load(weights_path, map_location="cpu", weights_only=True)
model = LSTMNet(input_size=4, hidden_size=64, num_layers=2, output_size=4)
model.load_state_dict(state_dict)
model.eval()

torch.manual_seed(42)
untrained_model = LSTMNet(input_size=4, hidden_size=64, num_layers=2, output_size=4)
untrained_model.eval()

# 1. In-distribution holdout (last 2000 of 10000 sequences from seed 42)
X_all, y_all = generate_synthetic_disaster_trajectories(num_sequences=10000, seq_len=6)
X_test = X_all[8000:]
y_test = y_all[8000:]
X_test_norm = (X_test - mean_X) / (std_X + 1e-6)

# 2. Shifted generator
def generate_shifted(num_sequences=2000, seed=888):
    rng = np.random.RandomState(seed)
    X_list, y_list = [], []
    horizons_min = np.array([5.0, 15.0, 30.0, 60.0])
    for _ in range(num_sequences):
        base_c = rng.uniform(10.0, 80.0)
        base_r = rng.uniform(300.0, 2500.0)
        teams = rng.uniform(0.5, 4.0)
        alpha = rng.uniform(0.025, 0.055) - (teams * 0.001)

        seq = []
        curr_c = base_c
        curr_r = base_r
        for step in range(6):
            c_val = max(1.0, curr_c + rng.normal(0.0, 1.0))
            crit_val = round(c_val * rng.uniform(0.20, 0.45), 1)
            r_val = max(50.0, curr_r + rng.normal(0.0, 20.0))
            seq.append([c_val, crit_val, r_val, teams])
            growth = math.exp(alpha * 5.0)
            curr_c = max(1.0, curr_c * growth)
            curr_r = max(50.0, curr_r * math.sqrt(growth))

        targets = []
        for m in horizons_min:
            true_mult = math.exp(alpha * m) + rng.normal(0.0, 0.02 * math.sqrt(m / 5.0))
            delta_factor = max(-0.5, (true_mult - 1.0) / (m / 15.0))
            targets.append(float(delta_factor))

        X_list.append(seq)
        y_list.append(targets)

    return np.array(X_list, dtype=np.float32), np.array(y_list, dtype=np.float32)

X_shift, y_shift = generate_shifted(num_sequences=2000)
X_shift_norm = (X_shift - mean_X) / (std_X + 1e-6)

minutes = np.array([5.0, 15.0, 30.0, 60.0])
analytic_deltas = np.array([(math.exp(0.015 * m) - 1.0) / (m / 15.0) for m in minutes], dtype=np.float32)

def evaluate_suite(X_norm, y_true):
    with torch.no_grad():
        lstm_preds = model(torch.from_numpy(X_norm)).numpy()
        untrained_preds = untrained_model(torch.from_numpy(X_norm)).numpy()
    analytic_preds = np.tile(analytic_deltas, (len(y_true), 1))
    persistence_preds = np.zeros_like(y_true)

    methods = {
        "Trained_LSTM": lstm_preds,
        "Analytic_Formula": analytic_preds,
        "Naive_Persistence": persistence_preds,
        "Untrained_Network": untrained_preds,
    }
    res = {}
    for name, p in methods.items():
        mae_hz = np.mean(np.abs(p - y_true), axis=0)
        rmse_hz = np.sqrt(np.mean((p - y_true) ** 2, axis=0))
        res[name] = {
            "mae": float(np.mean(mae_hz)),
            "rmse": float(np.mean(rmse_hz)),
            "+5m_mae": float(mae_hz[0]),
            "+15m_mae": float(mae_hz[1]),
            "+30m_mae": float(mae_hz[2]),
            "+60m_mae": float(mae_hz[3]),
        }
    return res

in_dist = evaluate_suite(X_test_norm, y_test)
out_dist = evaluate_suite(X_shift_norm, y_shift)

print("=== STANDARD IN-DISTRIBUTION (2,000 Holdout Sequences) ===")
print(f"{'Method':<20} | {'Overall MAE':<12} | {'Overall RMSE':<12} | {'+5m MAE':<10} | {'+15m MAE':<10}")
print("-" * 74)
for m, v in in_dist.items():
    print(f"{m:<20} | {v['mae']:12.5f} | {v['rmse']:12.5f} | {v['+5m_mae']:10.5f} | {v['+15m_mae']:10.5f}")

print("\n=== SHIFTED DISTRIBUTION (2,000 Out-of-Distribution Sequences) ===")
print(f"{'Method':<20} | {'Overall MAE':<12} | {'Overall RMSE':<12} | {'+5m MAE':<10} | {'+15m MAE':<10}")
print("-" * 74)
for m, v in out_dist.items():
    print(f"{m:<20} | {v['mae']:12.5f} | {v['rmse']:12.5f} | {v['+5m_mae']:10.5f} | {v['+15m_mae']:10.5f}")
