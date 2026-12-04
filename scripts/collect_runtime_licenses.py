"""Emit the locked Python runtime distributions and declared license metadata."""

import json
from importlib.metadata import distributions

ML_RUNTIME = {"scikit-learn", "scipy", "threadpoolctl", "joblib", "cloudpickle"}
REQUIRED = {
    "numpy",
    "rasterio",
    "pyside6",
    "opencv-contrib-python-headless",
    "pyogrio",
} | ML_RUNTIME

NAMES = {
    "lineament-core",
    "numpy",
    "rasterio",
    "opencv-contrib-python-headless",
    "pyogrio",
    "packaging",
    "pyside6",
    "pyside6-addons",
    "pyside6-essentials",
    "shiboken6",
    "affine",
    "attrs",
    "certifi",
    "click",
    "click-plugins",
    "cligj",
    "pyparsing",
} | REQUIRED
rows = []
for item in distributions():
    name = item.metadata.get("Name", "").lower()
    if name not in NAMES:
        continue
    rows.append(
        dict(
            name=name,
            version=item.version,
            license=item.metadata.get("License-Expression")
            or item.metadata.get("License")
            or "UNDECLARED",
            classifiers=[
                value
                for value in item.metadata.get_all("Classifier", [])
                if value.startswith("License ::")
            ],
        )
    )
missing = REQUIRED - {row["name"] for row in rows}
if missing:
    raise ValueError(
        f"Missing runtime license metadata for: {', '.join(sorted(missing))}"
    )
print(
    json.dumps(sorted(rows, key=lambda row: row["name"]), ensure_ascii=False, indent=2)
)
