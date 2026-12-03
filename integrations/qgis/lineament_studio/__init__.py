"""Thin QGIS entry point. Desktop and Core are separate processes."""


def classFactory(iface):  # QGIS API entry point.
    from .provider import Plugin

    return Plugin()
