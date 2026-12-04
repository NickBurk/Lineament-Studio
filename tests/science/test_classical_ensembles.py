import json
import math

import numpy as np
import pytest
from sklearn.ensemble import ExtraTreesClassifier, GradientBoostingClassifier
from sklearn.tree import DecisionTreeClassifier

from lineament_core.infrastructure.execution import Cancelled
from lineament_core.science.classical_ensembles import (
    EXTRA_TREES,
    GRADIENT_BOOST,
    _tree_data,
    train_ensemble,
)
from lineament_core.science.classical_forest import _features, _score

from .test_classical_forest import examples


def _leaf(tree, features):
    node = 0
    while tree["left"][node] != -1:
        feature = float(np.float32(features[tree["feature"][node]]))
        side = "left" if feature <= tree["threshold"][node] else "right"
        node = tree[side][node]
    return tree["value"][node]


def _predict(model, features):
    leaves = [_leaf(tree, features) for tree in model["trees"]]
    if model["method"] == EXTRA_TREES:
        return int(sum(leaves) / len(leaves) > 0.5)
    score = model["initial_raw_score"]
    for leaf in leaves:
        score += model["learning_rate"] * leaf
    return int(score > 0)


@pytest.mark.parametrize("method", (EXTRA_TREES, GRADIENT_BOOST))
def test_exported_trees_match_held_out_metrics_and_repeat(tmp_path, method):
    cohort = [row for row in examples() if row.split != "train"]
    training = [row for row in examples() if row.split == "train"]
    cohort += [row for row in training if row.label == 0][:6]
    cohort += [row for row in training if row.label == 1][:9]
    first, second = tmp_path / "model.json", tmp_path / "repeat.json"
    report = train_ensemble(method, cohort, 1, first, seed=-13)
    assert train_ensemble(method, reversed(cohort), 1, second, seed=-13) == report
    assert first.read_bytes() == second.read_bytes()
    assert report["effective_seed"] == 2**32 - 13
    model = json.loads(first.read_bytes())
    assert len(model["trees"]) == 64 and model["classes"] == [0, 1]
    estimator_cls = (
        ExtraTreesClassifier if method == EXTRA_TREES else GradientBoostingClassifier
    )
    baseline = estimator_cls(**report["parameters"])
    train = sorted(
        (row for row in cohort if row.split == "train"), key=lambda row: row.identity
    )
    train_features = [_features(row.geometry, 1) for row in train]
    baseline.fit(train_features, [row.label for row in train])
    if method == GRADIENT_BOOST:
        reference_init = baseline._raw_predict_init(
            np.asarray(train_features, dtype="float32")
        )
        assert model["initial_raw_score"] == reference_init[0, 0]
    for split, expected in report["metrics"].items():
        rows = [row for row in cohort if row.split == split]
        features = [_features(row.geometry, 1) for row in rows]
        predicted = [_predict(model, row) for row in features]
        reference = (
            baseline.predict_proba(features)[:, 1] > 0.5
            if method == EXTRA_TREES
            else baseline.decision_function(features) > 0
        )
        assert predicted == reference.tolist()
        assert _score([row.label for row in rows], predicted) == expected
        assert expected["balanced_accuracy"] == 1


def test_tree_input_rounding_and_exact_class_ties():
    classifier = DecisionTreeClassifier(max_depth=1).fit([[0.0], [2.0]], [0, 1])
    tree = _tree_data(classifier, classification=True)
    threshold = tree["threshold"][0]
    assert threshold == 1.0
    nearly_above = math.nextafter(threshold, math.inf)
    above_float32 = np.nextafter(np.float32(threshold), np.float32(math.inf))
    features = [[nearly_above], [above_float32]]
    assert [_leaf(tree, row) for row in features] == [0, 1]
    assert list(classifier.predict(features)) == [0, 1]
    assert (
        _predict({"method": EXTRA_TREES, "trees": [{"left": [-1], "value": [0.5]}]}, [])
        == 0
    )
    assert (
        _predict(
            {
                "method": GRADIENT_BOOST,
                "initial_raw_score": -0.5,
                "learning_rate": 0.1,
                "trees": [{"left": [-1], "value": [5]}],
            },
            [],
        )
        == 0
    )


@pytest.mark.parametrize("method", (EXTRA_TREES, GRADIENT_BOOST))
def test_cancellation_after_fit_prevents_model_file(tmp_path, method):
    stop = False

    def stop_after_fit(progress):
        nonlocal stop
        stop = progress >= 0.75

    path = tmp_path / "cancelled.json"
    with pytest.raises(Cancelled):
        train_ensemble(
            method,
            examples(),
            1,
            path,
            progress=stop_after_fit,
            cancelled=lambda: stop,
        )
    assert not path.exists()
