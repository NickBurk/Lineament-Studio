import hashlib
import json
from zipfile import ZipFile

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog

from lineament_core.science.classical_ensembles import EXTRA_TREES, GRADIENT_BOOST
from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow


def _wait(window):
    for _ in range(1500):
        if not window._busy:
            return
        QTest.qWait(20)
    raise AssertionError(window.statusBar().currentMessage())


@pytest.mark.parametrize(
    ("algorithm_id", "method"),
    (
        ("train_review_extra_trees", EXTRA_TREES),
        ("train_review_gradient_boost", GRADIENT_BOOST),
    ),
)
def test_trains_selected_classical_model_in_worker(
    tmp_path, monkeypatch, training_project, algorithm_id, method
):
    app = QApplication.instance() or QApplication([])
    assert app
    project, _, result, _, snapshot, dataset = training_project
    output = tmp_path / "selected.zip"
    window = ProjectWindow("en")
    controller = ProjectController(window)
    try:
        controller.open_project(project.root)
        _wait(window)
        assert window.actions["forest_train"].isEnabled()
        state = iter((str(dataset), str(snapshot)))
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (next(state), "")
        )
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *_, **__: (str(output), "")
        )
        monkeypatch.setattr(
            QInputDialog, "getItem", lambda *_, **__: (window.text[algorithm_id], True)
        )
        monkeypatch.setattr(QInputDialog, "getInt", lambda *_, **__: (23, True))
        window.actions["forest_train"].trigger()
        assert window._busy
        _wait(window)
        assert output.is_file(), window.statusBar().currentMessage()
        with ZipFile(output) as archive:
            model_data = archive.read("model.json")
            model = json.loads(model_data)
            report = json.loads(archive.read("metadata.json"))
            assert model["method"] == report["method"] == method
            assert report["source_result_id"] == result
            assert (
                report["model_checksum"]
                == "sha256:" + hashlib.sha256(model_data).hexdigest()
            )
            assert report["seed"] == 23
            assert set(report["metrics"]) == {"train", "validation", "test"}
    finally:
        controller.shutdown()
