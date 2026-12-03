"""Deterministic spatial territories and bounded windows for expert datasets."""

from dataclasses import dataclass

_SPLITS = ("train", "validation", "test")
MAX_CHIPS = 10_000


@dataclass(frozen=True, slots=True)
class ChipWindow:
    split: str
    column: int
    row: int
    size: int


def plan_chips(
    width: int,
    height: int,
    *,
    size: int = 256,
    stride: int = 128,
    ratios: tuple[int, int, int] = (70, 15, 15),
) -> tuple[ChipWindow, ...]:
    """Plan half-open windows in three separated source-pixel territories."""
    if any(type(value) is not int or value < 1 for value in (width, height)):
        raise ValueError("Raster dimensions must be positive integers")
    if (
        type(size) is not int
        or type(stride) is not int
        or not 1 <= stride <= size <= 1024
    ):
        raise ValueError("Expected 1 <= stride <= chip size <= 1024")
    if (
        type(ratios) is not tuple
        or len(ratios) != 3
        or any(type(value) is not int or value < 1 for value in ratios)
        or sum(ratios) != 100
    ):
        raise ValueError("Train, validation and test percentages must sum to 100")

    columns = width >= height
    axis, cross = (width, height) if columns else (height, width)
    boundaries = (
        0,
        axis * ratios[0] // 100,
        axis * (ratios[0] + ratios[1]) // 100,
        axis,
    )
    plan: list[ChipWindow] = []
    for index, split in enumerate(_SPLITS):
        start = boundaries[index] + (size - size // 2 if index else 0)
        end = boundaries[index + 1] - (size // 2 if index < 2 else 0)
        longitudinal = range(start, end - size + 1, stride)
        transverse = range(0, cross - size + 1, stride)
        if not longitudinal or not transverse:
            raise ValueError(f"Spatial territory {split} cannot fit a full chip")
        if (len(longitudinal) * len(transverse)) + len(plan) > MAX_CHIPS:
            raise ValueError("Spatial plan exceeds the bounded chip count")
        for along in longitudinal:
            for across in transverse:
                column, row = (along, across) if columns else (across, along)
                plan.append(ChipWindow(split, column, row, size))
    return tuple(plan)
