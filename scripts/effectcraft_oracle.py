"""Predeclared static-solid alpha oracle; no native application implementation."""

from __future__ import annotations

import hashlib

SOLID_BOUNDS = (112, 68, 208, 132)
BOUNDARY_BAND = 1


def validate_alpha_pixels(rgba: bytes, width: int, height: int) -> dict:
    if (width, height) != (320, 200) or len(rgba) != width * height * 4:
        raise ValueError("alpha oracle requires the exact authored RGBA320x200 frame")

    def pixel(x, y):
        offset = (y * width + x) * 4
        return tuple(rgba[offset : offset + 4])

    center = pixel(160, 100)
    if not (abs(center[0] - 255) <= 1 and center[1] <= 1 and center[2] <= 1 and abs(center[3] - 128) <= 1):
        raise ValueError("predeclared center must be straight-alpha red(255,0,0,128), tolerance1")
    alpha = rgba[3::4]
    left, top, right, bottom = SOLID_BOUNDS
    for y in range(height):
        for x in range(width):
            red, green, blue, opacity = pixel(x, y)
            inside = (
                left + BOUNDARY_BAND <= x < right - BOUNDARY_BAND and top + BOUNDARY_BAND <= y < bottom - BOUNDARY_BAND
            )
            outside = (
                x < left - BOUNDARY_BAND
                or x >= right + BOUNDARY_BAND
                or y < top - BOUNDARY_BAND
                or y >= bottom + BOUNDARY_BAND
            )
            if inside and abs(opacity - 128) > 1:
                raise ValueError("full authored solid interior must retain half alpha")
            if outside and opacity != 0:
                raise ValueError("all pixels beyond the declared one-pixel boundary band must be transparent")
            if not inside and not outside and opacity > 129:
                raise ValueError("bounded antialias pixels must not exceed authored half alpha")
            if opacity > 0 and (abs(red - 255) > 1 or green > 1 or blue > 1):
                raise ValueError("every nontransparent pixel must retain straight red RGB")
    expected_alpha_sum = (right - left) * (bottom - top) * 128
    # The coverage budget is one 8-bit quantization unit for every pixel in
    # the full support rectangle, including the explicitly checked AA band.
    quantization_budget = (right - left + 2 * BOUNDARY_BAND) * (bottom - top + 2 * BOUNDARY_BAND)
    if abs(sum(alpha) - expected_alpha_sum) > quantization_budget:
        raise ValueError("total alpha coverage differs from the authored 96x64 solid")
    # Opposite edges have independent coverage budgets: interior quantization
    # cannot compensate for a missing authored row or column.
    # Each strip is ordered (outer_band, authored_edge, inner_adjacent).
    edges = [
        [[(left + dx, y) for dx in (-1, 0, 1)] for y in range(top + 1, bottom - 1)],
        [[(right - 1 + dx, y) for dx in (1, 0, -1)] for y in range(top + 1, bottom - 1)],
        [[(x, top + dy) for dy in (-1, 0, 1)] for x in range(left + 1, right - 1)],
        [[(x, bottom - 1 + dy) for dy in (1, 0, -1)] for x in range(left + 1, right - 1)],
    ]
    for edge in edges:
        for outer, authored, _inner in edge:
            if pixel(*outer)[3] > pixel(*authored)[3]:
                raise ValueError("outer antialias band must not exceed authored edge alpha")
        # Include the adjacent AA band so edge coverage can be redistributed
        # there, retaining one quantization unit per support pixel.
        coverage = sum(pixel(x, y)[3] for strip in edge for x, y in strip)
        if abs(coverage - len(edge) * 2 * 128) > len(edge) * 3:
            raise ValueError("authored edge coverage differs from the 96x64 solid")
    return {
        "center_straight_rgba": list(center),
        "outside_alpha": 0,
        "rgba_sha256": hashlib.sha256(rgba).hexdigest(),
        "alpha_sha256": hashlib.sha256(alpha).hexdigest(),
        "solid_bounds": list(SOLID_BOUNDS),
        "all_pixels_checked": True,
        "boundary_band_pixels": BOUNDARY_BAND,
        "total_alpha": sum(alpha),
        "expected_total_alpha": expected_alpha_sum,
        "coverage_quantization_budget": quantization_budget,
    }
