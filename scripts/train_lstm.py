"""
AegisAI ML Intelligence — PyTorch LSTM Forecaster Training & Benchmark Script.

Trains a recurrent neural network sequence model for multi-horizon disaster trajectory forecasting:
- 10,000 synthetic trajectory sequences (exponential growth, containment, stochastic noise).
- 80/20 train/test split strictly by sequence (8,000 train, 2,000 test).
- Benchmarks against 3 baselines:
    1. Analytic formula (exponential rate)
    2. Naive persistence (flat future = last observed)
    3. Untrained random weights
- Evaluates MAE and RMSE per horizon (+5m, +15m, +30m, +60m).
- Saves weights to backend/app/modules/ml_intelligence/weights/lstm_forecaster_weights.pt
- Saves metadata to backend/app/modules/ml_intelligence/weights/lstm_forecaster_metadata.json
"""

import json
import math
import random
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

# Fixed seeds for deterministic reproducibility
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)


class LSTMNet(nn.Module):
    """Deep recurrent neural network for disaster time-series forecasting."""

    def __init__(self, input_size=4, hidden_size=64, num_layers=2, output_size=4):
        super().__init__()
        self.lstm = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True)
        self.fc = nn.Sequential(
            nn.Linear(hidden_size, 32),
            nn.ReLU(),
            nn.Linear(32, output_size),
        )

    def forward(self, x):
        out, _ = self.lstm(x)
        last_step = out[:, -1, :]
        return self.fc(last_step)


def generate_synthetic_disaster_trajectories(num_sequences: int = 10000, seq_len: int = 6):
    """
    Generates realistic disaster trajectory sequences.
    Features: [casualties, critical, radius_meters, active_teams]
    Targets: relative growth multipliers at 4 horizons [+5m, +15m, +30m, +60m].
    """
    rng = np.random.default_rng(SEED)
    X_list = []
    y_list = []

    horizons_min = np.array([5.0, 15.0, 30.0, 60.0])

    for _ in range(num_sequences):
        scenario_type = rng.choice(["rapid_fire", "contained_flood", "slow_industrial", "quake_aftermath"])
        base_c = rng.uniform(5.0, 50.0)
        base_r = rng.uniform(200.0, 1500.0)
        teams = rng.uniform(1.0, 10.0)

        # Baseline drift rates
        if scenario_type == "rapid_fire":
            alpha = rng.uniform(0.02, 0.04) - (teams * 0.002)
        elif scenario_type == "contained_flood":
            alpha = rng.uniform(0.005, 0.02) - (teams * 0.0025)
        elif scenario_type == "slow_industrial":
            alpha = rng.uniform(0.001, 0.015) - (teams * 0.001)
        else:
            alpha = rng.uniform(-0.005, 0.01)

        # 6 historical steps (t = -25m to 0m, 5-minute intervals)
        seq = []
        curr_c = base_c
        curr_r = base_r
        for step in range(seq_len):
            noise_c = rng.normal(0.0, 0.5)
            noise_r = rng.normal(0.0, 10.0)
            c_val = max(1.0, curr_c + noise_c)
            crit_val = round(c_val * rng.uniform(0.15, 0.35), 1)
            r_val = max(50.0, curr_r + noise_r)
            seq.append([c_val, crit_val, r_val, teams])

            # Next step step-growth
            growth = math.exp(max(-0.05, alpha * 5.0))
            curr_c = max(1.0, curr_c * growth)
            curr_r = max(50.0, curr_r * math.sqrt(growth))

        # Ground truth future growth at +5m, +15m, +30m, +60m from last observed step
        targets = []
        last_c = seq[-1][0]
        for m in horizons_min:
            true_mult = math.exp(alpha * m) + rng.normal(0.0, 0.02 * math.sqrt(m / 5.0))
            # Delta factor as model output: (mult - 1.0) / (m / 15.0)
            delta_factor = max(-0.5, (true_mult - 1.0) / (m / 15.0))
            targets.append(float(delta_factor))

        X_list.append(seq)
        y_list.append(targets)

    return np.array(X_list, dtype=np.float32), np.array(y_list, dtype=np.float32)


def train_and_benchmark():
    print("=" * 70)
    print("AEGIS-AI LSTM DISASTER FORECASTER TRAINING & BENCHMARK")
    print("=" * 70)

    # 1. Output directory
    weights_dir = (
        Path(__file__).resolve().parent.parent
        / "backend"
        / "app"
        / "modules"
        / "ml_intelligence"
        / "weights"
    )
    weights_dir.mkdir(parents=True, exist_ok=True)
    weights_path = weights_dir / "lstm_forecaster_weights.pt"
    metadata_path = weights_dir / "lstm_forecaster_metadata.json"

    # 2. Generate 10,000 synthetic sequences
    print("[1/5] Generating 10,000 synthetic disaster trajectories (seq_len=6, 4 features)...")
    X, y = generate_synthetic_disaster_trajectories(num_sequences=10000, seq_len=6)

    # 3. 80/20 train/test split strictly by sequence
    split_idx = int(0.80 * len(X))
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]
    print(f"[2/5] Sequence split: 8,000 train sequences, 2,000 test sequences (no leakage).")

    # Feature standardization
    mean_X = np.mean(X_train, axis=(0, 1), keepdims=True)
    std_X = np.std(X_train, axis=(0, 1), keepdims=True) + 1e-6
    X_train_norm = (X_train - mean_X) / std_X
    X_test_norm = (X_test - mean_X) / std_X

    train_dataset = TensorDataset(torch.from_numpy(X_train_norm), torch.from_numpy(y_train))
    train_loader = DataLoader(train_dataset, batch_size=64, shuffle=True)

    # 4. Instantiate and Train PyTorch LSTM
    model = LSTMNet(input_size=4, hidden_size=64, num_layers=2, output_size=4)
    untrained_model = LSTMNet(input_size=4, hidden_size=64, num_layers=2, output_size=4)
    # Freeze untrained baseline for comparison
    untrained_model.eval()

    criterion = nn.MSELoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-5)

    epochs = 30
    print(f"[3/5] Training PyTorch LSTM for {epochs} epochs on CPU...")
    model.train()
    for ep in range(epochs):
        total_loss = 0.0
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad()
            pred = model(batch_x)
            loss = criterion(pred, batch_y)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * len(batch_x)
        if (ep + 1) % 10 == 0 or ep == 0:
            print(f"      Epoch {ep+1:02d}/{epochs:02d} | Train MSE: {total_loss / len(X_train):.5f}")

    model.eval()

    # 5. Benchmark against 3 baselines on the 2,000 test sequences
    print("\n[4/5] Benchmarking Trained LSTM vs 3 Baselines on 2,000 Test Sequences...")
    horizons = ["+5m", "+15m", "+30m", "+60m"]
    minutes = [5.0, 15.0, 30.0, 60.0]

    with torch.no_grad():
        lstm_preds = model(torch.from_numpy(X_test_norm)).numpy()
        untrained_preds = untrained_model(torch.from_numpy(X_test_norm)).numpy()

    # Baseline 1: Analytic formula delta (exp(0.015 * m) - 1.0) / (m / 15.0)
    analytic_deltas = np.array([
        (math.exp(0.015 * m) - 1.0) / (m / 15.0)
        for m in minutes
    ], dtype=np.float32)
    analytic_preds = np.tile(analytic_deltas, (len(y_test), 1))

    # Baseline 2: Naive persistence (growth delta = 0.0)
    persistence_preds = np.zeros_like(y_test)

    # Compute per-horizon MAE and RMSE
    benchmark_results = {}
    methods = {
        "Trained_LSTM": lstm_preds,
        "Analytic_Formula": analytic_preds,
        "Naive_Persistence": persistence_preds,
        "Untrained_Network": untrained_preds,
    }

    for name, p in methods.items():
        mae_per_hz = np.mean(np.abs(p - y_test), axis=0)
        rmse_per_hz = np.sqrt(np.mean((p - y_test) ** 2, axis=0))
        benchmark_results[name] = {
            "overall_mae": round(float(np.mean(mae_per_hz)), 5),
            "overall_rmse": round(float(np.mean(rmse_per_hz)), 5),
            "horizons": {
                hz: {
                    "mae": round(float(mae_per_hz[i]), 5),
                    "rmse": round(float(rmse_per_hz[i]), 5),
                }
                for i, hz in enumerate(horizons)
            },
        }

    # Print summary table
    print("\n" + "=" * 68)
    print(f"{'Method':<20} | {'Overall MAE':<12} | {'Overall RMSE':<12} | {'+15m MAE':<10}")
    print("-" * 68)
    for name, res in benchmark_results.items():
        print(
            f"{name:<20} | {res['overall_mae']:<12.5f} | {res['overall_rmse']:<12.5f} | "
            f"{res['horizons']['+15m']['mae']:<10.5f}"
        )
    print("=" * 68)

    # 6. Save weights and metadata
    print(f"\n[5/5] Saving model weights and metadata...")
    torch.save(model.state_dict(), weights_path)
    print(f"      Saved weights to: {weights_path}")

    metadata = {
        "model_name": "LSTMDisasterForecaster",
        "architecture": "nn.LSTM(input_size=4, hidden_size=64, num_layers=2) -> Linear(32) -> Linear(4)",
        "framework": f"PyTorch {torch.__version__}",
        "is_synthetic": True,
        "synthetic_data_declaration": (
            "Trained on 10,000 synthetic disaster trajectory sequences generated with parametric "
            "spread rates, mitigation effects, and noise. Evaluated on 2,000 sequence-split holdout trajectories."
        ),
        "total_sequences": len(X),
        "train_sequences": len(X_train),
        "test_sequences": len(X_test),
        "epochs": epochs,
        "batch_size": 64,
        "input_features": ["casualties", "critical", "radius_meters", "active_teams"],
        "horizons_minutes": [5, 15, 30, 60],
        "feature_norm_mean": mean_X.squeeze().tolist(),
        "feature_norm_std": std_X.squeeze().tolist(),
        "benchmark_evaluation": benchmark_results,
        "random_seed": SEED,
    }

    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    print(f"      Saved metadata to: {metadata_path}")
    print("\nLSTM training and benchmark complete.")


if __name__ == "__main__":
    train_and_benchmark()
