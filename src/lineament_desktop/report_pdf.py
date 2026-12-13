"""Qt-backed PDF rendering for the Desktop-composed Worker."""

import base64
import os
import sys


def write_pdf(staged, html, map_image):
    from PySide6.QtCore import QMarginsF, QUrl
    from PySide6.QtGui import (
        QFont,
        QGuiApplication,
        QImage,
        QPageSize,
        QPdfWriter,
        QTextDocument,
    )

    # The generic Windows offscreen backend does not expose the native system
    # fonts. A QGuiApplication with the Windows backend needs no visible window.
    platform = "windows" if sys.platform == "win32" else "offscreen"
    app = QGuiApplication.instance() or QGuiApplication(
        ["lineament-report", "-platform", platform]
    )
    document = QTextDocument()
    if sys.platform == "win32":
        document.setDefaultFont(QFont("Segoe UI", 10))
    url = "lineament-report-map.png"
    image = QImage.fromData(base64.b64decode(map_image.split(",", 1)[1]), "PNG")
    if image.isNull():
        raise ValueError("PDF map could not be decoded")
    document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(url), image)
    document.setHtml(html.replace(map_image, url, 1))
    writer = QPdfWriter(str(staged))
    writer.setCreator("Lineament Studio")
    writer.setResolution(96)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(12, 12, 12, 12))
    document.print_(writer)
    del writer, document, app
    with staged.open("rb+") as output:
        header = output.read(5)
        end = output.seek(0, os.SEEK_END)
        output.seek(max(0, end - 64))
        if header != b"%PDF-" or not output.read().rstrip().endswith(b"%%EOF"):
            raise ValueError("Qt did not generate a complete PDF report")
        os.fsync(output.fileno())
