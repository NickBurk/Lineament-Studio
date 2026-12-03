"""QGIS 3.40 Processing integration for the standalone runtime."""

from os import environ
from pathlib import Path

from qgis.core import (
    QgsApplication,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination,
    QgsProcessingProvider,
)

from .runtime import run_single


class SingleAlgorithm(QgsProcessingAlgorithm):
    def name(self):
        return "lineaments"

    def displayName(self):
        return "Detect candidate lineaments"

    def group(self):
        return "Lineament Studio"

    def groupId(self):
        return "lineament_studio"

    def createInstance(self):
        return SingleAlgorithm()

    def shortHelpString(self):
        return (
            "Runs the local Canny/Hough SINGLE development profile through the standalone "
            "Lineament Studio runtime. Provide a small projected GeoTIFF DEM and a new GeoPackage. "
            "Automatically detected lineaments need independent interpretation."
        )

    def initAlgorithm(self, configuration=None):
        self.addParameter(
            QgsProcessingParameterFile(
                "DEM", "Local GeoTIFF DEM", fileFilter="GeoTIFF (*.tif *.tiff)"
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                "MODE", "Processing mode", ["SINGLE"], defaultValue=0
            )
        )
        self.addParameter(
            QgsProcessingParameterFile(
                "RUNTIME", "Lineament Studio executable", optional=True
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                "OUTPUT", "Candidate GeoPackage", "GeoPackage (*.gpkg)"
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        runtime = self.parameterAsFile(parameters, "RUNTIME", context) or environ.get(
            "LINEAMENT_STUDIO_RUNTIME"
        )
        if not runtime:
            raise QgsProcessingException(
                "Select the standalone Lineament Studio executable or configure LINEAMENT_STUDIO_RUNTIME."
            )
        dem = Path(self.parameterAsFile(parameters, "DEM", context))
        output = Path(self.parameterAsFileOutput(parameters, "OUTPUT", context))
        try:
            completed = run_single(Path(runtime), dem, output, feedback)
        except (OSError, ValueError) as error:
            raise QgsProcessingException(str(error)) from error
        return {"OUTPUT": str(output)} if completed else {}


class Provider(QgsProcessingProvider):
    def id(self):
        return "lineamentstudio"

    def name(self):
        return "Lineament Studio"

    def loadAlgorithms(self):
        self.addAlgorithm(SingleAlgorithm())


class Plugin:
    def __init__(self):
        self.provider = Provider()

    def initGui(self):
        self.initProcessing()

    def initProcessing(self):
        registry = QgsApplication.processingRegistry()
        if registry.providerById(self.provider.id()) is None:
            registry.addProvider(self.provider)

    def unload(self):
        registry = QgsApplication.processingRegistry()
        if registry.providerById(self.provider.id()) is self.provider:
            registry.removeProvider(self.provider)
