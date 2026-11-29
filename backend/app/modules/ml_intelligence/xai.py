"""
AegisAI ML Intelligence — Explainable AI (XAI) Engine with SHAP TreeExplainer.

Computes exact mathematical Shapley feature attributions using shap.TreeExplainer
on the trained XGBoost DisasterSeverityModel.
Provides honest feature importance and distinguishes mathematical feature
attributions from high-level narrative summaries.
"""

import io
from typing import Any
import numpy as np
import scipy.special
import structlog

from app.modules.ml_intelligence.severity_model import (
    DISASTER_TYPE_MAP,
    SEVERITY_CLASSES,
    DisasterSeverityModel,
)

logger = structlog.get_logger("aegis_ai.ml.xai")

FEATURE_NAMES = [
    "estimated_casualties",
    "critical_patients",
    "affected_radius_meters",
    "wind_speed_kmh",
    "rainfall_mm",
    "disaster_type",
    "priority",
]

_PATCHED_XGB = False


def _ensure_shap_xgb_patch() -> None:
    """
    Robust compatibility patch for XGBoost multiclass array base_score in SHAP 0.49+.
    XGBoost 3.x stores multiclass base_scores as array strings e.g. '[-1.84, 0.61, ...]'
    which breaks standard SHAP float conversion without this patch.
    """
    global _PATCHED_XGB
    if _PATCHED_XGB:
        return
    try:
        import shap.explainers._tree as st
        from shap.explainers._tree import decode_ubjson_buffer

        def _patched_xgb_loader_init(self: Any, xgb_model: Any) -> None:
            import xgboost as xgb

            st._check_xgboost_version(xgb.__version__)
            model = xgb_model

            raw = xgb_model.save_raw(raw_format="ubj")
            with io.BytesIO(raw) as fd:
                jmodel = decode_ubjson_buffer(fd)

            learner = jmodel["learner"]
            learner_model_param = learner["learner_model_param"]
            objective = learner["objective"]
            booster = learner["gradient_booster"]
            n_classes = max(int(learner_model_param["num_class"]), 1)
            n_targets = max(int(learner_model_param["num_target"]), 1)
            n_targets = max(n_targets, n_classes)

            if "gbtree" in booster and "model" not in booster:
                booster = booster["gbtree"]
            if booster["model"].get("iteration_indptr", None) is not None:
                iteration_indptr = np.asarray(booster["model"]["iteration_indptr"], dtype=np.int32)
                diff = np.diff(iteration_indptr)
            else:
                n_parallel_trees = int(booster["model"]["gbtree_model_param"]["num_parallel_tree"])
                diff = np.repeat(n_targets * n_parallel_trees, model.num_boosted_rounds())
            if np.any(diff != diff[0]):
                raise ValueError("vector-leaf is not yet supported.:", diff)

            self.n_trees_per_iter = int(diff[0])
            self.n_targets = n_targets
            raw_bs = learner_model_param["base_score"]
            if isinstance(raw_bs, str) and raw_bs.startswith("["):
                base_score = float(raw_bs.strip("[]").split(",")[0])
            else:
                base_score = float(raw_bs)
            self.base_score = base_score
            assert self.n_trees_per_iter > 0

            self.name_obj = objective["name"]
            self.name_gbm = booster["name"]
            if self.name_obj in ("binary:logistic", "reg:logistic"):
                self.base_score = scipy.special.logit(base_score)
            elif self.name_obj in ("reg:gamma", "reg:tweedie", "count:poisson", "survival:cox", "survival:aft"):
                self.base_score = np.log(self.base_score)
            else:
                self.base_score = base_score

            self.num_feature = int(learner_model_param["num_feature"])
            self.num_class = int(learner_model_param["num_class"])

            trees = booster["model"]["trees"]
            self.num_trees = len(trees)
            self.node_parents = []
            self.node_cleft = []
            self.node_cright = []
            self.node_sindex = []
            self.children_default = []
            self.sum_hess = []
            self.values = []
            self.thresholds = []
            self.threshold_types = []
            self.features = []
            self.split_types = []
            self.categories = []
            self.cat_feature_indices = None

            def to_integers(data: list[int]) -> np.ndarray:
                assert isinstance(data, list)
                return np.asanyarray(data, dtype=np.uint8)

            for i in range(self.num_trees):
                tree = trees[i]
                parents = np.asarray(tree["parents"])
                self.node_parents.append(parents)
                self.node_cleft.append(np.asarray(tree["left_children"], dtype=np.int32))
                self.node_cright.append(np.asarray(tree["right_children"], dtype=np.int32))
                self.node_sindex.append(np.asarray(tree["split_indices"], dtype=np.uint32))
                base_weight = np.asarray(tree["base_weights"], dtype=np.float32)
                if base_weight.size != self.node_cleft[-1].size:
                    raise ValueError("vector-leaf is not yet supported.")
                default_left = to_integers(tree["default_left"])
                default_child = np.where(default_left == 1, self.node_cleft[-1], self.node_cright[-1]).astype(np.int64)
                self.children_default.append(default_child)
                self.sum_hess.append(np.asarray(tree["sum_hessian"], dtype=np.float64))
                is_leaf = self.node_cleft[-1] == -1
                split_cond = np.asarray(tree["split_conditions"], dtype=np.float32)
                leaf_weight = np.where(is_leaf, split_cond, 0.0)
                thresholds = np.where(is_leaf, 0.0, split_cond)
                thresholds = np.where(is_leaf, 0.0, np.nextafter(thresholds, -np.float32(np.inf)))
                threshold_types = np.zeros_like(thresholds, dtype=np.int32)
                self.values.append(leaf_weight.reshape(leaf_weight.size, 1))
                self.thresholds.append(thresholds)
                self.threshold_types.append(threshold_types)
                split_idx = np.asarray(tree["split_indices"], dtype=np.int64)
                self.features.append(split_idx)
                split_types = to_integers(tree["split_type"])
                self.split_types.append(split_types)
                cat_segments = tree["categories_segments"]
                cat_sizes = tree["categories_sizes"]
                cat_nodes = tree["categories_nodes"]
                cats = tree["categories"]
                tree_categories = self.parse_categories(cat_nodes, cat_segments, cat_sizes, cats, self.node_cleft[-1])
                self.categories.append(tree_categories)

        st.XGBTreeModelLoader.__init__ = _patched_xgb_loader_init
        _PATCHED_XGB = True
    except Exception as patch_err:
        logger.warning("shap_xgb_patch_failed", error=str(patch_err))


class DisasterXAIExplainer:
    """
    Computes exact mathematical Shapley values (TreeSHAP) for DisasterSeverityModel predictions.
    Lazy-loads shap and fails safe with explanation: null and a reason string if unavailable.
    """

    _instance: Any = None

    def __init__(self) -> None:
        self.model_wrapper = DisasterSeverityModel.get_instance()
        self._explainer: Any = None

    @classmethod
    def get_instance(cls) -> "DisasterXAIExplainer":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _get_explainer(self) -> Any:
        """Lazy-load shap and TreeExplainer."""
        if self._explainer is not None:
            return self._explainer

        try:
            import shap  # noqa: F401
            import xgboost as xgb  # noqa: F401
            _ensure_shap_xgb_patch()

            if self.model_wrapper._model is not None:
                import shap
                self._explainer = shap.TreeExplainer(self.model_wrapper._model)
                logger.info("shap_tree_explainer_initialized", model="XGBoost")
                return self._explainer
            return None
        except ImportError as e:
            logger.warning("shap_or_xgboost_missing_for_tree_explainer", error=str(e))
            return None
        except Exception as e:
            logger.warning("shap_tree_explainer_init_failed", error=str(e))
            return None

    def explain_prediction(self, payload: dict[str, Any]) -> dict[str, Any]:
        """
        Calculates exact TreeSHAP attributions for the predicted severity class.

        Returns:
            - explanation dict or {"explanation": None, "reason": "..."}
        """
        explainer = self._get_explainer()
        if explainer is None or self.model_wrapper._model is None:
            return {
                "explanation": None,
                "reason": "TreeSHAP explanation unavailable: shap or xgboost is not initialized in environment.",
            }

        # 1. Base prediction
        pred = self.model_wrapper.predict_severity(payload)
        pred_severity = pred["predicted_severity"]
        pred_idx = SEVERITY_CLASSES.index(pred_severity)

        features = self.model_wrapper.extract_features(payload)
        raw_vals = [
            payload.get("estimated_casualties", 0),
            payload.get("critical_patients", 0),
            payload.get("affected_radius_meters", 100),
            payload.get("wind_speed_kmh", 15.0),
            payload.get("rainfall_mm", 0.0),
            payload.get("disaster_type", "FIRE"),
            payload.get("priority", 3.0),
        ]

        try:
            # 2. Compute TreeSHAP values
            shap_vals = explainer.shap_values(features)

            # Handle shape version differences (list of arrays vs 3D array)
            if isinstance(shap_vals, list):
                class_shap = shap_vals[pred_idx][0]
            elif hasattr(shap_vals, "ndim") and shap_vals.ndim == 3:
                class_shap = shap_vals[0, :, pred_idx]
            else:
                class_shap = shap_vals[0]

            # Base value (prior log-odds margin for predicted class)
            expected_vals = explainer.expected_value
            if isinstance(expected_vals, (list, np.ndarray)):
                base_value = float(expected_vals[pred_idx])
            else:
                base_value = float(expected_vals)

            contributions = []
            for i, name in enumerate(FEATURE_NAMES):
                val = float(class_shap[i])
                contributions.append({
                    "feature": name,
                    "value": raw_vals[i],
                    "contribution": round(val, 6),
                    "abs_contribution": round(abs(val), 6),
                })

            # Sort by absolute contribution descending
            contributions.sort(key=lambda x: x["abs_contribution"], reverse=True)

            total_margin = base_value + sum(c["contribution"] for c in contributions)

            top_factors = [f"{c['feature']} ({c['value']})" for c in contributions[:3]]
            narrative = (
                f"The incident was classified as {pred_severity} with {round(pred['confidence'] * 100, 1)}% confidence. "
                f"Primary contributing factors identified by TreeSHAP: {', '.join(top_factors)}."
            )

            return {
                "method": "TreeSHAP",
                "output_space": "log-odds margin",
                "model_name": "XGBoost-DisasterSeverity",
                "predicted_class": pred_severity,
                "predicted_class_index": pred_idx,
                "base_value": round(base_value, 6),
                "feature_contributions": contributions,
                "raw_margin": round(total_margin, 6),
                "narrative_summary": narrative,
            }

        except Exception as e:
            logger.warning("shap_computation_failed", error=str(e))
            return {
                "explanation": None,
                "reason": f"TreeSHAP calculation failed during inference: {str(e)}",
            }
