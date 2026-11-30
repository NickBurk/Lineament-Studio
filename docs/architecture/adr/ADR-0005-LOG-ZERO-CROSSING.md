# ADR-0005 — LoG zero crossing for DET-002

Status: proposed for independent scientific review. OQ-04 remains open for
representative noise, terrain and threshold sensitivity validation.

## Decision

Use a discrete approximation of the scale-normalized Laplacian of Gaussian
with the existing OpenCV runtime. The bounded window profile accepts a
valid uint8 grayscale window and converts samples to float64 intensity
[0,1]. The DEM-to-grayscale step follows the existing DET-001 normalization
when the LoG detector is connected to project processing.

Sigma is in pixels, finite and in [0.5, 16]. Use a separable sampled Gaussian
normalized to unit sum, with radius ceil(4 sigma) and reflected boundaries
(OpenCV BORDER_REFLECT_101). Apply the five-point Laplacian to the smoothed
image and multiply by sigma squared. Store sigma, radius, threshold,
normalization, response and crossing conventions in provenance. The threshold
is an explicit minimum opposite-sign response difference in normalized
intensity units, finite and strictly positive. The Gaussian and response
threshold provide the initial noise suppression. There is no additional
denoising stage.

Inspect horizontal and vertical adjacent samples for opposite signs.
If their response difference is at least the threshold, mark the endpoint
with smaller absolute response. Within 1e-12, break ties toward the smaller row or column.
For a single numerical zero flanked by opposite signs on the same axis,
mark the zero if the flanking response difference meets the threshold.
A response within 1e-12 of zero is treated as zero. Do not bridge plateaus
of two or more zero samples. Union the horizontal and vertical edge masks.
Suppress a border of radius plus two pixels to exclude crossings influenced
by reflected samples or an incomplete stencil. Empty interior is an error.
Reject masked or nonfinite samples before filtering. This profile does not
claim full-raster equivalence across independent windows.

## Acceptance

- A vertical or horizontal ideal step on a sufficiently large interior gives
  a single edge within one pixel of the step. Reversing polarity gives the
  same mask. A constant plane gives no edges.
- A centered impulse gives a symmetric crossing neighborhood at the expected
  scale. Compare response to an independent scalar separable convolution and
  five-point stencil with max absolute error 1e-12 on small analytic fixtures.
- An exact zero with opposite signs marks one sample. Zero plateaus do not
  bridge. Increasing the response threshold never adds edges. A low-amplitude
  perturbation below a chosen fixture threshold contributes no edges.
- Verify invalid sigma and threshold, insufficient interior, orientation,
  masks and the one-million-pixel profile cap. Keep geological interpretation
  and field calibration separate from synthetic acceptance.
