import cv2
import numpy as np
import pytest

from lineament_core.science.classical_forest import (
    Example,
    SPLITS,
    _features,
    _score,
    train_forest,
)


def examples():
    return [
        Example(
            f"{split}-{label}-{index}",
            (
                (sector * 1000 + index * 6, 0),
                (sector * 1000 + index * 6 + 6 + 90 * label, 0),
            ),
            split,
            label,
        )
        for sector, split in enumerate(SPLITS)
        for label in (0, 1)
        for index in range(10)
    ]


def test_generated_forest_is_repeatable_and_evaluates_held_out_examples(tmp_path):
    cohort = examples()
    folder = tmp_path / "Обученные модели"
    folder.mkdir()
    first, second = folder / "случайный лес.yml", folder / "повтор.yml"
    report = train_forest(cohort, 1, first, seed=13)
    assert train_forest(reversed(cohort), 1, second, seed=13) == report
    assert first.read_bytes() == second.read_bytes()
    assert report["metrics"]["test"]["confusion"] == {
        "tn": 10,
        "tp": 10,
        "fp": 0,
        "fn": 0,
    }
    assert report["metrics"]["validation"]["f1"] == 1
    storage = cv2.FileStorage(
        first.read_text(encoding="utf-8"),
        cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY,
    )
    model = cv2.ml.RTrees_create()
    try:
        model.read(storage.getFirstTopLevelNode())
    finally:
        storage.release()
    item = next(row for row in cohort if row.split == "test" and row.label == 1)
    assert (
        model.predict(np.asarray([_features(item.geometry, 1)], dtype="float32"))[1][
            0, 0
        ]
        == 1
    )


def test_requires_both_classes_per_split_and_rejects_reversed_geometry_leakage(
    tmp_path,
):
    rows = examples()
    path = tmp_path / "invalid.yml"
    with pytest.raises(ValueError, match="test must contain both"):
        train_forest(
            [row for row in rows if row.split != "test" or row.label == 1], 1, path
        )
    copy = Example("different-fid", rows[0].geometry[::-1], "test", 0)
    with pytest.raises(ValueError, match="leaks across"):
        train_forest([*rows, copy], 1, path)
    assert not path.exists()
    assert _score([0, 1], [0, 0])["precision"] is None
