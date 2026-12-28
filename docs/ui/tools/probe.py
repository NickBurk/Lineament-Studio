"""Read the actual Qt presentation and descriptor declarations, without a project."""

import ast
import hashlib
import json
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QLineEdit,
    QSlider,
    QSpinBox,
)

from lineament_core import worker, wire
from lineament_core.application import AlgorithmDescriptor, _Missing
from lineament_core.infrastructure.data import exchange_jobs
from lineament_core.science import curvature, detection, lrm, slope, tpi
from lineament_desktop import controller, workspace


def collect():
    app = QApplication.instance() or QApplication([])
    result = {"wire": wire.PROTOCOL_VERSION, "descriptors": {}, "desktop": {}}
    for mod in (
        worker,
        exchange_jobs,
        curvature,
        detection,
        lrm,
        slope,
        tpi,
        controller,
    ):
        for name, obj in vars(mod).items():
            items = obj.values() if isinstance(obj, dict) and name.isupper() else [obj]
            for desc in items:
                if not isinstance(desc, AlgorithmDescriptor):
                    continue
                key = desc.algorithm.id + "@" + str(desc.algorithm.version)
                result["descriptors"][key] = {
                    "source": mod.__name__ + "." + name,
                    "inputs": sorted(desc.input_names),
                    "outputs": sorted(desc.output_kinds),
                    "params": {
                        k: dict(
                            kind=str(v.kind.value),
                            optional=v.optional,
                            **(
                                {}
                                if v.default is _Missing.VALUE
                                else {"default": v.default}
                            ),
                        )
                        for k, v in desc.parameters.items()
                    },
                    "spec": desc.scientific_spec,
                }
    for lang in ("ru", "en"):
        view = workspace.ProjectWindow(lang)
        data = {"actions": {}, "controls": {}, "docks": {}}
        for key, action in view.actions.items():
            data["actions"][key] = [
                action.text(),
                action.objectName(),
                action.shortcut().toString(),
            ]
        for dock in view.findChildren(QDockWidget):
            data["docks"][dock.objectName()] = dock.windowTitle()
        for key, w in vars(view).items():
            if isinstance(w, (QSpinBox, QDoubleSpinBox, QSlider)):
                v = dict(
                    min=w.minimum(),
                    max=w.maximum(),
                    value=w.value(),
                    step=w.singleStep(),
                )
                if isinstance(w, QDoubleSpinBox):
                    v["decimals"] = w.decimals()
            elif isinstance(w, QLineEdit):
                v = {"value": w.text()}
            elif isinstance(w, QCheckBox):
                v = {"value": w.isChecked()}
            elif isinstance(w, QComboBox):
                v = {
                    "value": w.currentData(),
                    "choices": [w.itemData(i) for i in range(w.count())],
                }
            else:
                continue
            data["controls"][key] = dict(
                v,
                objectName=w.objectName(),
                help=w.whatsThis(),
                widget=type(w).__name__,
            )
        data["algorithm_settings"] = {}
        for j in range(view.algorithm.count()):
            view.algorithm.setCurrentIndex(j)
            data["algorithm_settings"][view.algorithm.currentData()] = {
                "tile": view.tile.value() if view.tile.isEnabled() else None,
                "length_hint": view.hough_length.whatsThis(),
            }
        data["routes"] = {
            action.objectName(): action.text()
            for action in view.workspace_menu.actions()
        }
        data["menus"] = {}
        names = {action: name for name, action in view.actions.items()}
        for entry in view.menuBar().actions():
            menu = entry.menu()
            assert menu is not None
            title = entry.text().replace("&", "")
            for item in menu.actions():
                if item in names:
                    key = names[item]
                    assert key not in data["menus"], key
                    data["menus"][key] = title
        assert set(data["menus"]) == set(names.values())
        data["assistant"] = [
            view.assistant.command.objectName(),
            view.assistant.command.shortcut().toString(),
            view.assistant.objectName(),
        ]
        result["desktop"][lang] = data
        view.close()
        view.deleteLater()
        app.processEvents()
    result["bindings"] = {}
    result["source_sha256"] = {}
    for p in sorted(Path("src/lineament_desktop").glob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        entries = {}
        for fn in ast.walk(tree):
            if not isinstance(fn, ast.FunctionDef):
                continue
            for node in ast.walk(fn):
                if not isinstance(node, ast.Call):
                    continue
                tag = ast.unparse(node.func)
                if tag.endswith(
                    (
                        ".connect",
                        ".setRange",
                        ".setMaximum",
                        ".setMinimum",
                        ".setObjectName",
                        ".setValue",
                        ".setDecimals",
                        ".setSingleStep",
                    )
                ):
                    entries.setdefault(str(node.lineno), ast.unparse(node))
                if tag in {
                    "QAction",
                    "QDockWidget",
                    "QDialog",
                    "QPushButton",
                    "QToolButton",
                    "QLineEdit",
                    "QSpinBox",
                    "QDoubleSpinBox",
                    "QComboBox",
                    "QCheckBox",
                    "QMenu",
                    "QSlider",
                    "QTableWidget",
                    "QTreeWidget",
                }:
                    entries.setdefault(str(node.lineno), ast.unparse(node))
        if entries:
            result["bindings"][p.name] = entries
    for p in (
        sorted(Path("src").glob("lineament_*/*.py"))
        + sorted(Path("src/lineament_core/science").glob("*.py"))
        + sorted(Path("src/lineament_core/infrastructure/data").glob("*.py"))
    ):
        result["source_sha256"][p.as_posix()] = hashlib.sha256(
            p.read_bytes().replace(b"\\r\\n", b"\\n")
        ).hexdigest()
    return result


if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=True, sort_keys=True, default=str))
