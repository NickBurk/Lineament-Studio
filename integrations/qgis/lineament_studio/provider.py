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
    QgsProcessingParameterNumber,
    QgsProcessingProvider,
)

from .runtime import run_processing


class SingleAlgorithm(QgsProcessingAlgorithm):
    mode = "SINGLE"
    output_label = "Candidate GeoPackage"
    output_filter = "GeoPackage (*.gpkg)"

    def name(self):
        return "lineaments"

    def displayName(self):
        return "Detect candidate lineaments"

    def group(self):
        return "Lineament Studio"

    def groupId(self):
        return "lineament_studio"

    def createInstance(self):
        return type(self)()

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
                "MODE", "Processing mode", [self.mode], defaultValue=0
            )
        )
        self.addParameter(
            QgsProcessingParameterFile(
                "RUNTIME", "Lineament Studio executable", optional=True
            )
        )
        self.addParameter(
            QgsProcessingParameterFileDestination(
                "OUTPUT", self.output_label, self.output_filter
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
            distance = (
                self.parameterAsDouble(parameters, "DISTANCE_M", context)
                if self.mode == "ENSEMBLE"
                else 0
            )
            completed = run_processing(
                Path(runtime),
                dem,
                output,
                feedback,
                mode=self.mode,
                distance_m=distance,
            )
        except (OSError, ValueError) as error:
            raise QgsProcessingException(str(error)) from error
        return {"OUTPUT": str(output)} if completed else {}


class GuardedAlgorithm(SingleAlgorithm):
    mode = "GUARDED"

    def name(self):
        return "lineaments_guarded"

    def displayName(self):
        return "Detect candidate lineaments with a NoData mask"

    def shortHelpString(self):
        return (
            "Runs guarded Canny/Hough 1.4.0 over a projected GeoTIFF of at most "
            "one million cells. Saves native projected geometry and mask provenance "
            "to a new GeoPackage. The input DEM and user projects stay unchanged."
        )


class HillshadeAlgorithm(SingleAlgorithm):
    mode = "HILLSHADE"
    output_label = "Hillshade GeoTIFF"
    output_filter = "GeoTIFF (*.tif)"

    def name(self):
        return "hillshade"

    def displayName(self):
        return "Calculate Lineament Studio Hillshade"

    def shortHelpString(self):
        return (
            "Runs the Hillshade Worker on a small projected GeoTIFF with declared "
            "vertical units. Uses azimuth 315°, altitude 45°, and z-factor 1."
        )


class EnsembleAlgorithm(SingleAlgorithm):
    mode = "ENSEMBLE"
    output_label = "Ensemble GeoPackage"

    def name(self):
        return "ensemble"

    def displayName(self):
        return "Compare 24 lineament configurations"

    def shortHelpString(self):
        return (
            "Runs eight azimuths and three spatial scales of the bounded "
            "Canny/Hough development profile. Specify the matching tolerance "
            "in metres and supply a DEM with at least 96 cells per side. "
            "Outputs projected candidate traces and support evidence."
        )

    def initAlgorithm(self, configuration=None):
        super().initAlgorithm(configuration)
        self.addParameter(
            QgsProcessingParameterNumber(
                "DISTANCE_M",
                "Matching tolerance in metres",
                QgsProcessingParameterNumber.Double,
                8.0,
                False,
                0.0,
            )
        )


class Provider(QgsProcessingProvider):
    def id(self):
        return "lineamentstudio"

    def name(self):
        return "Lineament Studio"

    def loadAlgorithms(self):
        for algorithm in (
            SingleAlgorithm,
            GuardedAlgorithm,
            HillshadeAlgorithm,
            EnsembleAlgorithm,
        ):
            self.addAlgorithm(algorithm())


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
