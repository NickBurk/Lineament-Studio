"""Synthetic Project/Dataset Builder fixture for source and frozen QA."""

from contextlib import contextmanager


@contextmanager
def training_project(tmp_path):
    from datetime import datetime, timezone
    from uuid import UUID, uuid4

    import numpy as np
    import rasterio
    from rasterio.transform import Affine

    from lineament_core.infrastructure.data.dataset_export import export_dataset
    from lineament_core.infrastructure.data.project import Project
    from lineament_core.infrastructure.data.review_snapshot import (
        export_review_snapshot,
        review_source,
    )
    from lineament_core.review import ReviewDecision, ReviewSet, ReviewStatus

    affine = Affine(2, 0, 500000, 0, -2, 5500000)
    path = tmp_path / "striped-dem.tif"
    values = np.broadcast_to(((np.arange(128) // 8) % 2) * 100, (64, 128)).astype(
        "int16"
    )
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=128,
        height=64,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=affine,
    ) as layer:
        layer.write(values, 1)
        layer.set_band_unit(1, "m")
    project = Project.create(tmp_path / "project")
    try:
        dem = project.add_dem(path, "copy")
        result = project.register_result(
            source_id=dem,
            job_id=str(uuid4()),
            detection={
                "window": [0, 0, 128, 64],
                "canny": {"sigma": 1, "low": 15, "high": 50},
                "hough": {
                    "rho": 1,
                    "theta": np.pi / 180,
                    "votes": 20,
                    "min_length": 40,
                    "max_gap": 1,
                },
                "percentile": True,
            },
        )
        source, count = review_source(project, UUID(result))
        assert count >= 7
        when = datetime(2026, 12, 3, 10, tzinfo=timezone.utc)
        decisions = tuple(
            ReviewDecision(
                i,
                ReviewStatus.ACCEPTED if i % 2 else ReviewStatus.REJECTED,
                i,
                i,
                when,
                geometry=(affine @ (x, 9.5), affine @ (x, 45.5 if i % 2 else 21.5)),
                geometry_reason="Synthetic identifiable field trace",
            )
            for i, x in enumerate((10.5, 16.5, 85.5, 91.5, 109.5, 118.5), 1)
        )
        decisions = (
            *decisions,
            ReviewDecision(
                7,
                ReviewStatus.ACCEPTED,
                7,
                7,
                when,
                geometry=(affine @ (15.5, 16.5), affine @ (115.5, 16.5)),
                geometry_reason="Long trace deliberately crosses split territories",
            ),
        )
        review = ReviewSet(
            uuid4(), uuid4(), "Training fixture", source, when, decisions
        )
        snapshot = tmp_path / "snapshot.json"
        dataset = tmp_path / "dataset.zip"
        export_review_snapshot(project, review, snapshot)
        export_dataset(
            project, snapshot, dataset, size=8, stride=8, ratios=(60, 20, 20)
        )
        yield project, source, result, review, snapshot, dataset
    finally:
        project.close()
