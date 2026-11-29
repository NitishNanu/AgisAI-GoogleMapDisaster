"""
AegisAI - Real PPO Reinforcement Learning Policy Training & Benchmark Script.

Trains a real Proximal Policy Optimization (PPO) agent via Stable-Baselines3
on the Gymnasium DisasterResponseGymEnv environment.
Benchmarks against:
1. Random baseline policy
2. Heuristic RuleBasedDispatchPolicy
3. Trained PPO Agent
Reports mean episode reward and std over 100 seeded episodes.
"""

import os
import sys
import json
from pathlib import Path

# Add backend to sys.path
backend_path = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_path))

import numpy as np
import gymnasium as gym
from stable_baselines3 import PPO
from stable_baselines3.common.evaluation import evaluate_policy

from app.modules.ml_intelligence.rl_env import DisasterResponseGymEnv, RuleBasedDispatchPolicy


def evaluate_custom_policy(env, policy_func, n_episodes=100, seed_start=1000):
    rewards = []
    actions_taken = []
    for ep in range(n_episodes):
        obs, info = env.reset(seed=seed_start + ep, options={"randomize": True})
        done = False
        ep_reward = 0.0
        while not done:
            action = policy_func(obs, info)
            actions_taken.append(action)
            obs, rew, terminated, truncated, info = env.step(action)
            ep_reward += rew
            done = terminated or truncated
        rewards.append(ep_reward)
    return float(np.mean(rewards)), float(np.std(rewards)), actions_taken


def main():
    print("=" * 60)
    print("AegisAI - PPO Reinforcement Learning Policy Evaluation")
    print("=" * 60)

    env = DisasterResponseGymEnv(max_steps=30)
    n_eval_episodes = 100

    # 1. Random Policy Evaluation
    np.random.seed(42)
    def random_policy(obs, info):
        return env.action_space.sample()

    random_mean, random_std, _ = evaluate_custom_policy(env, random_policy, n_eval_episodes)
    print(f"1. Random Policy Mean Reward: {random_mean:.2f} +/- {random_std:.2f}")

    # 2. Rule-Based Policy Evaluation
    def rule_based_policy(obs, info):
        casualties = obs[1] * 50.0
        critical = obs[2] * 20.0
        radius = obs[3] * 1000.0
        res = RuleBasedDispatchPolicy.select_action({
            "estimated_casualties": casualties,
            "critical_patients": critical,
            "affected_radius_meters": radius,
            "disaster_type": "FIRE",
        })
        return res["action_index"]

    rule_mean, rule_std, _ = evaluate_custom_policy(env, rule_based_policy, n_eval_episodes)
    print(f"2. Rule-Based Policy Mean Reward: {rule_mean:.2f} +/- {rule_std:.2f}")

    # 3. Constant Action Baselines
    const_means = {}
    for k in range(5):
        m, s, _ = evaluate_custom_policy(env, lambda obs, info, k=k: k, n_eval_episodes)
        const_means[k] = (m, s)
        print(f"   Constant Action {k} ({RuleBasedDispatchPolicy.ACTION_LABELS[k]}): {m:.2f} +/- {s:.2f}")

    # 4. Train Real PPO Agent
    print("\nTraining real PPO Agent (Stable-Baselines3, CPU, fixed seed 42, 25,000 steps)...")
    np.random.seed(42)
    ppo_model = PPO(
        "MlpPolicy",
        env,
        learning_rate=3e-4,
        n_steps=256,
        batch_size=64,
        n_epochs=10,
        gamma=0.99,
        seed=42,
        verbose=0,
    )
    ppo_model.learn(total_timesteps=25000)

    # 5. Evaluate Trained PPO Agent
    def ppo_policy_fn(obs, info):
        action, _ = ppo_model.predict(obs, deterministic=True)
        return int(action)

    ppo_mean, ppo_std, ppo_actions = evaluate_custom_policy(env, ppo_policy_fn, n_eval_episodes)
    print(f"3. Trained PPO Agent Mean Reward: {ppo_mean:.2f} +/- {ppo_std:.2f}")

    from collections import Counter
    counts = Counter(ppo_actions)
    total_steps = len(ppo_actions)
    print(f"\nPPO Action Distribution ({total_steps} steps across {n_eval_episodes} episodes):")
    action_dist = {}
    for k in range(5):
        cnt = counts.get(k, 0)
        pct = (cnt / total_steps) * 100 if total_steps > 0 else 0
        action_dist[k] = {"count": cnt, "percentage": round(pct, 2)}
        print(f"   Action {k} ({RuleBasedDispatchPolicy.ACTION_LABELS[k]}): {cnt} ({pct:.1f}%)")

    weights_dir = backend_path / "app" / "modules" / "ml_intelligence" / "weights"
    weights_dir.mkdir(parents=True, exist_ok=True)
    model_save_path = weights_dir / "ppo_dispatch_agent.zip"
    ppo_model.save(str(model_save_path))
    print(f"\nModel saved to {model_save_path}")

    report = {
        "evaluation_episodes": n_eval_episodes,
        "seed_range": [1000, 1000 + n_eval_episodes],
        "reward_formulation": "exploit_proof_terminal_bonus",
        "random_baseline": {"mean_reward": round(random_mean, 2), "std_reward": round(random_std, 2)},
        "rule_based_policy": {"mean_reward": round(rule_mean, 2), "std_reward": round(rule_std, 2)},
        "constant_action_baselines": {
            str(k): {"label": RuleBasedDispatchPolicy.ACTION_LABELS[k], "mean_reward": round(const_means[k][0], 2), "std_reward": round(const_means[k][1], 2)}
            for k in range(5)
        },
        "ppo_agent": {
            "mean_reward": round(ppo_mean, 2),
            "std_reward": round(ppo_std, 2),
            "action_distribution": action_dist,
        },
        "ppo_beats_rule_based": bool(ppo_mean > rule_mean),
        "active_exposed_policy": "ppo" if ppo_mean > rule_mean else "rule_based",
        "environment_declaration": "toy synthetic environment",
    }

    meta_path = weights_dir / "ppo_dispatch_metadata.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"Evaluation report written to {meta_path}")



if __name__ == "__main__":
    main()
