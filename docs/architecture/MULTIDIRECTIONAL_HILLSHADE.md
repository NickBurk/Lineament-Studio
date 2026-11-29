# Multidirectional Hillshade 1.0.0

CHAT01 selected Weighted Lambertian Average for PRE-002. Register
`multidirectional_hillshade` version `1.0.0` alongside the existing Hillshade.
This method has its own formula and does not claim GDAL multidirectional equivalence.

Reuse the projected DEM, calibration, Horn stencil and bounded raster writer
from the Hillshade pipeline. Apply band scale and vertical metres per unit and
z-factor to elevation differences. Convert the Horn column and row derivatives
through the inverse transpose of the full affine linear part and divide by the
CRS metres per unit. Compute the unit normal from `(-gx,-gy,1)` once per tile.
For each ordered azimuth clockwise from grid north, accumulate
`max(0, n·(cos(alt) sin(az), cos(alt) cos(az), sin(alt)))` using normalized
weights. Use float64 for gradient and accumulation, then encode float32 [0,1].
Memory scales with tile area independent of direction count.

Default azimuths are 0, 45, 90, 135, 180, 225, 270, 315 degrees, with uniform
weights, 45 degrees altitude, z-factor 1, tile 512 and halo 1. Reject duplicate
azimuths, nonfinite inputs, azimuth outside [0,360), altitude outside (0,90],
nonpositive scales, and weights with mismatched length, negative values or a
nonpositive or nonfinite sum. Validate directions even when their weight is zero.
Use a valid full 3×3 stencil. Edges and invalid stencils have value -1 and an
internal validity mask. Preserve source CRS and affine.

Record algorithm, version, ordered azimuths and weights, altitude, band and
calibration, horizontal and vertical conversion, z-factor and tile in provenance.
Use the existing Worker lifecycle, cancellation before commit and result
publication. Desktop exposes the algorithm through its existing processing path.

## Acceptance

Compare valid pixels to an independent scalar oracle with maximum absolute
error 1e-6 intensity on analytic fixtures. Test flat terrain against sin(alt),
single direction against Hillshade, and tilted terrain with unequal weights
and a direction whose dot product clips to zero. Include rotated affine,
mixed units, calibrated elevations and an exactly representable offset.
Require identical masks and float32 values between tiled and single-window
runs. Check exact nodata values, internal mask and output metadata after reopen.
Exercise validation, Worker publication/provenance and Desktop selection.
Representative terrain, performance and external comparisons remain tracked
by the existing open scientific questions.

The registry supports optional parameters with no static default for directions
and weights. The parameter model resolves omitted directions to the eight
defaults and omitted weights to uniform weights for the selected directions.
Explicit arrays are validated as supplied. This additive registry metadata
preserves existing required parameters and does not alter the JSONL schema.
