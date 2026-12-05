"""Explainable QA and labeling order over an already verified detection cohort."""

from collections import Counter

from lineament_core.infrastructure.execution import check_cancelled

from .ensemble import match_runs

_FLAGS = ("outside_coverage", "duplicate_geometry", "window_edge", "ambiguous_cluster")


def _boundary_flags(geometry, inverse, coverage):
    left, top, width, height = coverage
    right, bottom = left + width, top + height
    outside = edge = False
    for point in geometry:
        x, y = inverse @ point
        if not (left <= x < right and top <= y < bottom):
            outside = True
        elif min(x - left, right - x, y - top, bottom - y) <= 1:
            edge = True
    return outside, edge


def build_review_advice(
    runs,
    selected_id,
    review_statuses,
    *,
    affine,
    coverage,
    metres_per_unit,
    distance_m,
    cancelled=lambda: False,
):
    selected = next((run for run in runs if run.id == selected_id), None)
    if selected is None or selected.state != "completed":
        raise ValueError("Selected candidate layer is outside the comparable cohort")
    matches = match_runs(
        runs,
        metres_per_unit=metres_per_unit,
        distance_m=distance_m,
        cancelled=cancelled,
    )
    by_candidate = {
        int(identity): match
        for match in matches
        for run, identity in match.members
        if run == selected_id
    }
    visits = Counter(
        tuple(sorted(candidate.endpoints)) for candidate in selected.candidates
    )
    inverse = ~affine
    candidates = []
    for candidate in selected.candidates:
        check_cancelled(cancelled)
        fid = int(candidate.id)
        agreement = by_candidate[fid]
        outside, edge = _boundary_flags(candidate.endpoints, inverse, coverage)
        geometry = tuple(sorted(candidate.endpoints))
        flags = [
            flag
            for flag, present in zip(
                _FLAGS,
                (outside, visits[geometry] > 1, edge, agreement.ambiguous_count > 0),
                strict=True,
            )
            if present
        ]
        candidates.append(
            {
                "fid": fid,
                "status": review_statuses.get(fid),
                "flags": flags,
                "run_support": agreement.run_support,
                "run_count": agreement.run_count,
                "family_support": agreement.family_support,
                "family_count": agreement.family_count,
                "stability": agreement.stability if agreement.run_count >= 2 else None,
                "family_agreement": agreement.detector_agreement
                if agreement.family_count >= 2
                else None,
            }
        )

    def priority(candidate):
        stability = candidate["stability"]
        agreement = candidate["family_agreement"]
        return (
            *(flag not in candidate["flags"] for flag in _FLAGS),
            stability if stability is not None else float("inf"),
            agreement if agreement is not None else float("inf"),
            candidate["fid"],
        )

    pending = sorted(
        (
            candidate
            for candidate in candidates
            if candidate["status"] in (None, "pending")
        ),
        key=priority,
    )
    return candidates, [candidate["fid"] for candidate in pending]
