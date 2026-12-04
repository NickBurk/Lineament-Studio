"""Train bounded binary tree ensembles and export finite, inspectable models."""

import json

from lineament_core.infrastructure.execution import check_cancelled, notify

from .classical_forest import FEATURES, _score, training_arrays

VERSION = "1.0.0"
EXTRA_TREES = "sklearn-extra-trees"
GRADIENT_BOOST = "sklearn-gradient-boosting"
_TREE_COUNT = 64
_LEARNING_RATE = 0.1


def _tree_data(estimator, *, classification):
    tree = estimator.tree_
    values = tree.value[:, 0]
    return {
        "left": tree.children_left.tolist(),
        "right": tree.children_right.tolist(),
        "feature": tree.feature.tolist(),
        "threshold": tree.threshold.tolist(),
        "value": values[:, int(classification)].tolist(),
    }


def train_ensemble(
    method,
    examples,
    metres_per_unit,
    model_path,
    *,
    seed=1,
    cancelled=lambda: False,
    progress=lambda _: None,
):
    """Fit on train only, evaluate immutable splits, and write portable tree data."""
    import numpy as np
    import sklearn
    from scipy.special import logit
    from sklearn.ensemble import ExtraTreesClassifier, GradientBoostingClassifier
    from threadpoolctl import threadpool_limits

    arrays, identities = training_arrays(examples, metres_per_unit, seed, cancelled)
    effective_seed = seed & 0xFFFFFFFF
    common = {
        "n_estimators": _TREE_COUNT,
        "min_samples_leaf": 2,
        "random_state": effective_seed,
    }
    if method == EXTRA_TREES:
        parameters = {
            **common,
            "max_depth": 12,
            "max_features": "sqrt",
            "bootstrap": False,
            "n_jobs": 1,
        }
        model = ExtraTreesClassifier(**parameters)
    elif method == GRADIENT_BOOST:
        parameters = {
            **common,
            "max_depth": 3,
            "learning_rate": _LEARNING_RATE,
            "subsample": 1.0,
            "loss": "log_loss",
        }
        model = GradientBoostingClassifier(**parameters)
    else:
        raise ValueError(f"Unknown classical model: {method}")
    classification = method == EXTRA_TREES
    check_cancelled(cancelled)
    with threadpool_limits(limits=1):
        model.fit(*arrays["train"])
        check_cancelled(cancelled)
        notify(progress, 0.75)
        metrics = {}
        for split, (features, labels) in arrays.items():
            check_cancelled(cancelled)
            if classification:
                predictions = model.predict_proba(features)[:, 1] > 0.5
            else:
                predictions = model.decision_function(features) > 0.0
            metrics[split] = _score(labels, predictions)
    export = {
        "version": VERSION,
        "method": method,
        "classes": [0, 1],
        "features": FEATURES,
        "trees": [],
    }
    if classification:
        estimators = model.estimators_
    else:
        prior_one = model.init_.class_prior_[1]
        export["initial_raw_score"] = float(logit(prior_one))
        export["learning_rate"] = _LEARNING_RATE
        estimators = model.estimators_.ravel()
    for estimator in estimators:
        check_cancelled(cancelled)
        export["trees"].append(_tree_data(estimator, classification=classification))
    model_path.write_text(
        json.dumps(export, allow_nan=False, separators=(",", ":"), sort_keys=True),
        encoding="utf-8",
    )
    return {
        "version": VERSION,
        "runtime": {"scikit-learn": sklearn.__version__, "numpy": np.__version__},
        "method": method,
        "seed": seed,
        "effective_seed": effective_seed,
        "feature_schema_version": 1,
        "features": FEATURES,
        "parameters": parameters,
        "metrics": metrics,
        "confidence": "uncalibrated-classification",
        "examples": identities,
    }
