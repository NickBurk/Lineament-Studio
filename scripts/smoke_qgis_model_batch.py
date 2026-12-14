"""Use the native QGIS Python environment to run a saved model and batch."""

import argparse
import os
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
    sys.path.insert(0, os.environ["QGIS_PLUGINPATH"])

    from qgis.core import (
        QgsApplication,
        QgsProcessingContext,
        QgsProcessingFeedback,
        QgsProcessingModelAlgorithm,
        QgsProcessingModelChildAlgorithm,
        QgsProcessingModelChildParameterSource,
        QgsProcessingModelOutput,
        QgsProject,
        QgsRasterLayer,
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
    print("QGIS saved Modeler Hillshade ran and produced GeoTIFF.", flush=True)

    from qgis.PyQt.QtCore import QEventLoop, Qt, QTimer
    from processing.gui.BatchAlgorithmDialog import BatchAlgorithmDialog

    algorithm = app.processingRegistry().createAlgorithmById(
        "lineamentstudio:hillshade"
    )

    class ObservedBatchDialog(BatchAlgorithmDialog):
        def handleAlgorithmResults(self, algorithm, context, feedback, parameters):
            super().handleAlgorithmResults(algorithm, context, feedback, parameters)
            completed.append(parameters["OUTPUT"])
            print(f"QGIS Batch callback: {parameters['OUTPUT']}", flush=True)

        def createSummaryTable(self, algorithm_results, errors):
            super().createSummaryTable(algorithm_results, errors)
            summary.append((len(algorithm_results), len(errors)))
            print(f"QGIS Batch summary: {summary[-1]}", flush=True)

    completed = []
    summary = []
    dialog = ObservedBatchDialog(algorithm)
    # Retain the native test dialog until the final summary callback.
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
    dialog.show()
    dialog_closed = False

    def mark_closed():
        nonlocal dialog_closed
        dialog_closed = True

    dialog.destroyed.connect(mark_closed)
    outputs = [scratch / f"batch-{i}.tif" for i in range(2)]
    dialog.execute(
        [
            {"DEM": str(dem), "RUNTIME": str(runtime), "MODE": 0, "OUTPUT": str(output)}
            for output in outputs
        ]
    )
    expected = set(map(str, outputs))
    loop = QEventLoop()
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    monitor = QTimer()

    def check_batch():
        if (
            summary == [(len(outputs), 0)]
            and set(completed) == expected
            and all(path.is_file() for path in outputs)
            and (dialog_closed or not dialog.cancelButton().isEnabled())
        ):
            loop.quit()

    monitor.timeout.connect(check_batch)
    monitor.start(100)
    deadline.start(45000)
    loop.exec()
    monitor.stop()
    assert deadline.isActive(), (completed, summary, dialog_closed)
    deadline.stop()
    assert set(completed) == expected and len(completed) == len(outputs), completed
    for output in outputs:
        raster = QgsRasterLayer(str(output), output.stem, "gdal")
        assert raster.isValid() and raster.bandCount() == 1, output
        del raster
    print(
        "QGIS Batch Processing generated two independent Hillshade GeoTIFFs.",
        flush=True,
    )
    QgsProject.instance().clear()
    if not dialog_closed:
        dialog.close()
    app.processEvents()
    print("QGIS Batch fixture cleanup completed.", flush=True)


if __name__ == "__main__":
    main()
