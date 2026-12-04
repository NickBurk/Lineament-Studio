"""Self-contained offline scientific report for a verified detection cohort."""

import base64
import json
import math
import os
from dataclasses import asdict
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from lineament_core.infrastructure.execution import check_cancelled, digest_file, notify
from lineament_core.infrastructure.gis.raster import open_tiff

from .ensemble import read_detection_runs
from .structure import axial_rose, metrics

VERSION = "1.0.0"
_PREVIEW_EDGE = 640

_LABELS = {
    "ru": {
        "title": "Научный отчёт Lineament Studio",
        "map": "Карта кандидатов на линеаменты",
        "caption": "Исходная сетка DEM. Голубые линии — автоматические кандидаты.",
        "orientation": "Осевая ориентация, градусы от севера координатной сетки",
        "counts": "Число сегментов",
        "azimuth": "Азимут от 0° до 180°",
        "runs": "Параметры и происхождение прогонов",
        "summary": "Сводка",
        "limitation": "Результаты описывают кандидатов. Для геологического вывода нужна независимая проверка.",
    },
    "en": {
        "title": "Lineament Studio scientific report",
        "map": "Candidate lineament map",
        "caption": "Source DEM grid. Cyan lines show automatically detected candidates.",
        "orientation": "Axial orientation in degrees from grid north",
        "counts": "Segment count",
        "azimuth": "Bearing from 0° to 180°",
        "runs": "Run parameters and provenance",
        "summary": "Summary",
        "limitation": "Results describe candidates. Geological interpretation requires independent evidence.",
    },
}


def _png(image):
    import cv2

    ok, output = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Report image encoding failed")
    return "data:image/png;base64," + base64.b64encode(output).decode("ascii")


def _map_image(path, crs, band, coverage, lines, cancelled):
    import cv2
    import numpy as np
    from affine import Affine
    from rasterio.enums import Resampling
    from rasterio.windows import Window

    _, _, width, height = coverage
    scale = min(1.0, _PREVIEW_EDGE / max(width, height))
    columns, rows = max(1, round(width * scale)), max(1, round(height * scale))
    check_cancelled(cancelled)
    with open_tiff(path) as dataset:
        if dataset.crs != crs:
            raise ValueError("Report DEM CRS changed")
        window = Window(*coverage)
        raw = dataset.read(
            band,
            window=window,
            out_shape=(rows, columns),
            masked=True,
            resampling=Resampling.nearest,
        )
        valid = ~np.ma.getmaskarray(raw) & np.isfinite(raw.data)
        nodata = dataset.nodatavals[band - 1]
        if nodata is not None and math.isfinite(nodata):
            valid &= raw.data != nodata
        if not valid.any():
            raise ValueError("Report map has no observed DEM samples")
        inverse = ~(
            dataset.window_transform(window)
            @ Affine.scale(width / columns, height / rows)
        )

    data = raw.data[valid].astype(np.float64) * 0.5
    low, high = map(float, np.percentile(data, (2, 98), method="linear"))
    gray = np.full((rows, columns), 34, dtype="uint8")
    if high > low and math.isfinite(high - low):
        gray[valid] = np.rint(
            45 + 155 * ((np.clip(data, low, high) - low) / (high - low))
        ).astype("uint8")
    else:
        gray[valid] = 125
    canvas = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    for line in lines:
        check_cancelled(cancelled)
        a, b = [
            tuple(round(value - 0.5) for value in (inverse @ point))
            for point in line.endpoints
        ]
        if any(abs(value) >= 2**31 for value in (*a, *b)):
            raise ValueError("Report segment exceeds preview coordinate range")
        cv2.line(canvas, a, b, (247, 215, 66), 1, lineType=cv2.LINE_AA)
    return _png(canvas)


def _orientation_chart(bins, labels):
    heights = [item[2] for item in bins]
    maximum = max(heights, default=0)
    bars = []
    for start, end, count, _length in bins:
        height = 100 * count / maximum if maximum else 0
        bars.append(
            f'<li><span>{count}</span><i style="height:{height:.4f}%" '
            f'title="{start:g}–{end:g}°: {count}"></i><small>{start:g}°</small></li>'
        )
    return (
        f'<p>{labels["counts"]}</p><ol class="chart">{"".join(bars)}</ol>'
        f"<p>{labels['azimuth']}</p>"
    )


def _orientation_pdf_table(bins, labels):
    maximum = max((item[2] for item in bins), default=0)
    rows = []
    for start, end, count, _length in bins:
        width = round(140 * count / maximum) if maximum else 0
        bar = (
            f'<table cellspacing="0"><tr><td bgcolor="#00767c" width="{width}">&nbsp;</td></tr></table>'
            if width
            else ""
        )
        rows.append(
            f"<tr><td>{start:g}–{end:g}°</td><td>{count}</td><td>{bar}</td></tr>"
        )
    return (
        f'<table border="1" cellspacing="0" cellpadding="4"><tr>'
        f"<th>{labels['azimuth']}</th><th>{labels['counts']}</th><th></th></tr>"
        f"{''.join(rows)}</table>"
    )


def _write_pdf(staged, html, map_image):
    from PySide6.QtCore import QMarginsF, QUrl
    from PySide6.QtGui import (
        QGuiApplication,
        QImage,
        QPageSize,
        QPdfWriter,
        QTextDocument,
    )

    app = QGuiApplication.instance() or QGuiApplication(
        ["lineament-report", "-platform", "offscreen"]
    )
    document = QTextDocument()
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


def export_scientific_report(
    root,
    source_id,
    destination,
    *,
    language="ru",
    output_format="html",
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    if language not in _LABELS:
        raise ValueError("Report requires RU or EN")
    if output_format not in {"html", "pdf"}:
        raise ValueError("Report requires HTML or PDF")
    labels = _LABELS[language]
    check_cancelled(cancelled)
    source, path, crs, runs, evidence, coverage, band = read_detection_runs(
        root, source_id
    )
    if digest_file(path, cancelled) != source["checksum"]:
        raise ValueError("Report DEM changed before map preparation")
    lines = tuple(line for run in runs for line in run.candidates)
    map_image = _map_image(path, crs, band, coverage, lines, cancelled)
    if digest_file(path, cancelled) != source["checksum"]:
        raise ValueError("Report DEM changed during map preparation")
    notify(progress, 0.6)
    factor = crs.linear_units_factor[1]
    measured = [metrics(line.endpoints, metres_per_unit=factor) for line in lines]
    rose = axial_rose(measured)
    summary = {
        "report_version": VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "source_asset_id": source_id,
        "source_version_id": source["source_version_id"],
        "source_checksum": source["checksum"],
        "crs": crs.to_wkt(),
        "band": band,
        "coverage_source_pixels": coverage,
        "segment_count": len(lines),
        "total_length_m": math.fsum(item.length_m for item in measured),
        "orientation": asdict(rose),
    }
    from lineament_core.infrastructure.data.project import Project

    project = Project.open(root)
    try:
        results = {item["id"]: item for item in project.snapshot()["results"]}
    finally:
        project.close()
    details = []
    for item in evidence:
        check_cancelled(cancelled)
        record = results.get(item["id"])
        if record is None or record["checksum"] != item["checksum"]:
            raise ValueError("Report detection provenance changed")
        run = {**item, "provenance": record["provenance"]}
        details.append(
            f"<details open><summary>{escape(item['algorithm'])} {escape(item['algorithm_version'])}</summary>"
            f"<pre>{escape(json.dumps(run, ensure_ascii=False, indent=2, allow_nan=False))}</pre></details>"
        )
    chart = (
        _orientation_pdf_table(rose.bins, labels)
        if output_format == "pdf"
        else _orientation_chart(rose.bins, labels)
    )
    text = f"""<!doctype html>
<html lang="{language}">
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{labels["title"]}</title>
<style>
body{{margin:2rem auto;max-width:62rem;padding:0 1rem;font:16px/1.5 system-ui;color:#16232e;background:#f7fafb}}
img{{display:block;max-width:100%;height:auto;border-radius:.35rem}} figure{{margin:0}}
section{{margin:2rem 0}} pre{{overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}}
.chart{{display:flex;list-style:none;padding:0;gap:.22rem;align-items:end;height:11rem}}
.chart li{{position:relative;display:grid;grid-template-rows:1.5rem 1fr 1.5rem;align-items:end;flex:1;height:100%;text-align:center;min-width:0}}
.chart i{{display:block;background:#00767c;min-height:0}} .chart small{{font-size:.64rem}}
</style>
<h1>{labels["title"]}</h1>
<p>{labels["limitation"]}</p>
<section><h2>{labels["map"]}</h2><figure><img alt="{labels["caption"]}" src="{map_image}"><figcaption>{labels["caption"]}</figcaption></figure></section>
<section><h2>{labels["orientation"]}</h2>{chart}</section>
<section><h2>{labels["summary"]}</h2><pre>{escape(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))}</pre></section>
<section><h2>{labels["runs"]}</h2>{"".join(details)}</section>
</html>
"""
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / f"report.{output_format}"
        check_cancelled(cancelled)
        if output_format == "pdf":
            _write_pdf(staged, text, map_image)
        else:
            with staged.open("xb") as output:
                output.write(text.encode("utf-8"))
                output.flush()
                os.fsync(output.fileno())
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
        notify(progress, 1)
