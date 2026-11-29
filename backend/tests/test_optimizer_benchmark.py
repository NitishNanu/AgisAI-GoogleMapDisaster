"""
Benchmark and Correctness Tests for Dispatch Optimization (F-27.1):
- Demonstrates concrete mathematical counterexample where greedy assignment is suboptimal.
- Compares Scipy linear_sum_assignment (Hungarian algorithm) vs greedy nearest-first.
- Benchmarks execution time and cost optimality gap across 10x10, 50x50, 100x100 problem sizes.
"""

import time
import numpy as np
import pytest
from scipy.optimize import linear_sum_assignment


def greedy_assignment(cost_matrix: np.ndarray) -> tuple[list[int], list[int], float]:
    """
    Greedy nearest-first assignment algorithm:
    Iterates row by row, assigning the lowest available cost column.
    """
    n_rows, n_cols = cost_matrix.shape
    assigned_cols = set()
    row_ind = []
    col_ind = []
    total_cost = 0.0

    for r in range(n_rows):
        # Sort available columns by cost
        row_costs = cost_matrix[r]
        available_cols = [c for c in range(n_cols) if c not in assigned_cols]
        if not available_cols:
            break
        best_col = min(available_cols, key=lambda c: row_costs[c])
        assigned_cols.add(best_col)
        row_ind.append(r)
        col_ind.append(best_col)
        total_cost += float(row_costs[best_col])

    return row_ind, col_ind, total_cost


def test_greedy_suboptimal_counterexample():
    """
    Concrete counterexample where greedy nearest-first makes a myopic choice
    that results in a strictly higher total cost than the globally optimal Scipy solver.

    Cost Matrix:
      Agent 0: [ 1,  10]  (e.g. Unit 0 is 1km from Incident 0, 10km from Incident 1)
      Agent 1: [ 2, 100]  (e.g. Unit 1 is 2km from Incident 0, 100km from Incident 1)

    - Greedy assigns Agent 0 -> Incident 0 (cost 1), leaving Agent 1 -> Incident 1 (cost 100).
      Total Greedy Cost = 101.
    - Optimal assigns Agent 0 -> Incident 1 (cost 10), Agent 1 -> Incident 0 (cost 2).
      Total Optimal Cost = 12.
    """
    cost_matrix = np.array([
        [1.0, 10.0],
        [2.0, 100.0],
    ])

    # 1. Greedy execution
    _, _, greedy_cost = greedy_assignment(cost_matrix)

    # 2. Scipy linear_sum_assignment (Hungarian algorithm)
    row_ind, col_ind = linear_sum_assignment(cost_matrix)
    optimal_cost = float(cost_matrix[row_ind, col_ind].sum())

    assert greedy_cost == 101.0
    assert optimal_cost == 12.0
    assert optimal_cost < greedy_cost, f"Optimal cost ({optimal_cost}) should be strictly less than greedy ({greedy_cost})"


@pytest.mark.parametrize("matrix_size", [10, 50, 100])
def test_solver_benchmark_sizes(matrix_size: int):
    """
    Benchmark Scipy Hungarian algorithm vs Greedy assignment across problem sizes:
    Measures execution time (ms), asserts optimal_cost <= greedy_cost, and records optimality gap.
    """
    rng = np.random.default_rng(42)
    trials = 50
    greedy_times = []
    optimal_times = []
    gaps = []

    for _ in range(trials):
        # Generate random transit cost matrix with U(1.0, 100.0) distribution
        cost_matrix = rng.uniform(1.0, 100.0, size=(matrix_size, matrix_size))

        # Measure Greedy
        t0 = time.perf_counter()
        _, _, g_cost = greedy_assignment(cost_matrix)
        t_greedy = (time.perf_counter() - t0) * 1000.0
        greedy_times.append(t_greedy)

        # Measure Scipy Hungarian
        t1 = time.perf_counter()
        r_ind, c_ind = linear_sum_assignment(cost_matrix)
        opt_cost = float(cost_matrix[r_ind, c_ind].sum())
        t_opt = (time.perf_counter() - t1) * 1000.0
        optimal_times.append(t_opt)

        assert opt_cost <= g_cost + 1e-6, f"Optimal {opt_cost} cannot exceed greedy {g_cost}"
        gap_pct = ((g_cost - opt_cost) / opt_cost) * 100.0
        gaps.append(gap_pct)

    avg_g_time = np.mean(greedy_times)
    avg_opt_time = np.mean(optimal_times)
    avg_gap = np.mean(gaps)

    print(
        f"\n[Matrix {matrix_size:3d}x{matrix_size:3d}] "
        f"Scipy Hungarian: {avg_opt_time:6.3f}ms | "
        f"Greedy: {avg_g_time:6.3f}ms | "
        f"Average Optimality Gap: {avg_gap:5.2f}%"
    )

    # Scipy is very fast on CPU even for 100x100 (< 50ms)
    assert avg_opt_time < 100.0
