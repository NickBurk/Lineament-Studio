"""Use the native QGIS Python environment to run a saved model and batch."""

import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--dem", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args()
    dem, runtime, scratch = args.dem, args.runtime, args.scratch
    plugin_path = Path(__file__).resolve().parents[1] / "integrations" / "qgis"
    sys.path.insert(0, str(plugin_path))

    from qgis.core import (
        QgsApplication,
        QgsProcessingContext,
        QgsProcessingFeedback,
        QgsProcessingModelAlgorithm,
        QgsProcessingModelChildAlgorithm,
        QgsProcessingModelChildParameterSource,
        QgsProcessingModelOutput,
    )
    from lineament_studio.provider import Provider

    QgsApplication.setPrefixPath(str(args.prefix), True)
    app = QgsApplication([], True)
    app.initQgis()
    sys.path.insert(0, str(Path(QgsApplication.pkgDataPath()) / "python" / "plugins"))
    provider = Provider()
    assert app.processingRegistry().addProvider(provider)
    model = QgsProcessingModelAlgorithm()
    model.setName("terrain_check")
    child = QgsProcessingModelChildAlgorithm()
    assert child.setAlgorithmId("lineamentstudio:hillshade")
    child.setChildId("shade")
    for name, value in {"DEM": str(dem), "MODE": 0, "RUNTIME": str(runtime)}.items():
        child.addParameterSources(
            name, [QgsProcessingModelChildParameterSource.fromStaticValue(value)]
        )
    output = QgsProcessingModelOutput("shaded")
    output.setChildId("shade")
    output.setChildOutputName("OUTPUT")
    output.setName("shaded")
    child.setModelOutputs({"shaded": output})
    model.addChildAlgorithm(child)
    model.updateDestinationParameters()
    path = scratch / "probe.model3"
    assert model.toFile(str(path))
    restored = QgsProcessingModelAlgorithm()
    assert restored.fromFile(str(path))
    parameters = [
        p.name() for p in restored.parameterDefinitions() if p.isDestination()
    ]
    assert len(parameters) == 1, parameters
    result, ok = restored.run(
        {parameters[0]: str(scratch / "shaded.tif")},
        QgsProcessingContext(),
        QgsProcessingFeedback(),
        catchExceptions=False,
    )
    assert ok and (scratch / "shaded.tif").is_file(), result
    print("QGIS saved Modeler Hillshade ran and produced GeoTIFF.")

    from qgis.PyQt.QtCore import QEventLoop, QTimer
    from processing.gui.BatchAlgorithmDialog import BatchAlgorithmDialog

    algorithm = app.processingRegistry().createAlgorithmById(
        "lineamentstudio:hillshade"
    )

    class ObservedBatchDialog(BatchAlgorithmDialog):
        def handleAlgorithmResults(self, algorithm, context, feedback, parameters):
            super().handleAlgorithmResults(algorithm, context, feedback, parameters)
            completed.append(parameters["OUTPUT"])

    completed = []
    dialog = ObservedBatchDialog(algorithm)
    outputs = [scratch / f"batch-{i}.tif" for i in range(2)]
    dialog.execute(
        [
            {"DEM": str(dem), "RUNTIME": str(runtime), "MODE": 0, "OUTPUT": str(output)}
            for output in outputs
        ]
    )
    loop = QEventLoop()
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    monitor = QTimer()

    def check_batch():
        if (
            all(path.is_file() for path in outputs)
            and app.taskManager().countActiveTasks() == 0
        ):
            loop.quit()

    monitor.timeout.connect(check_batch)
    monitor.start(100)
    deadline.start(20000)
    loop.exec()
    monitor.stop()
    assert deadline.isActive(), (completed, app.taskManager().countActiveTasks())
    deadline.stop()
    assert set(map(str, outputs)) == set(completed), completed
    print("QGIS Batch Processing generated two independent Hillshade GeoTIFFs.")


if __name__ == "__main__":
    main()
