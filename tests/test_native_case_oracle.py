import pytest

from scripts.effectcraft_oracle import validate_alpha_pixels


def frame():
    rgba = bytearray(320 * 200 * 4)
    for y in range(68, 132):
        for x in range(112, 208):
            offset = (y * 320 + x) * 4
            rgba[offset : offset + 4] = bytes((255, 0, 0, 128))
    return rgba


def test_predeclared_alpha_oracle_accepts_original_static_solid():
    result = validate_alpha_pixels(bytes(frame()), 320, 200)
    assert result["center_straight_rgba"] == [255, 0, 0, 128]


@pytest.mark.parametrize("bad", [(128, 0, 0, 128), (255, 0, 0, 255), (255, 0, 0, 0), (0, 255, 0, 128)])
def test_oracle_rejects_premultiplied_rgb_lost_alpha_or_wrong_color(bad):
    rgba = frame()
    offset = (100 * 320 + 160) * 4
    rgba[offset : offset + 4] = bytes(bad)
    with pytest.raises(ValueError):
        validate_alpha_pixels(bytes(rgba), 320, 200)


def test_oracle_rejects_nontransparent_background():
    rgba = frame()
    rgba[3] = 255
    with pytest.raises(ValueError):
        validate_alpha_pixels(bytes(rgba), 320, 200)


def test_oracle_rejects_single_dot_that_matches_the_old_center_samples():
    rgba = bytearray(320 * 200 * 4)
    offset = (100 * 320 + 160) * 4
    rgba[offset : offset + 4] = bytes((255, 0, 0, 128))
    with pytest.raises(ValueError, match="interior"):
        validate_alpha_pixels(bytes(rgba), 320, 200)


def test_oracle_rejects_wrong_extent_even_when_center_and_outside_samples_match():
    rgba = frame()
    for y in range(68, 132):
        offset = (y * 320 + 207) * 4
        rgba[offset : offset + 4] = bytes(4)
    with pytest.raises(ValueError, match="coverage"):
        validate_alpha_pixels(bytes(rgba), 320, 200)


def test_oracle_rejects_off_sample_alpha_speck():
    rgba = frame()
    offset = (55 * 320 + 17) * 4
    rgba[offset : offset + 4] = bytes((255, 0, 0, 128))
    with pytest.raises(ValueError, match="transparent"):
        validate_alpha_pixels(bytes(rgba), 320, 200)


@pytest.mark.parametrize("edge", ["left", "right", "top", "bottom"])
def test_geometry_loss_cannot_be_masked_by_interior_alpha_quantization(edge):
    rgba = frame()
    for y in range(68, 132):
        for x in range(112, 208):
            offset = (y * 320 + x) * 4
            missing = {"left": x == 112, "right": x == 207, "top": y == 68, "bottom": y == 131}[edge]
            rgba[offset : offset + 4] = bytes(4) if missing else bytes((255, 0, 0, 129))
    with pytest.raises(ValueError, match="edge coverage"):
        validate_alpha_pixels(bytes(rgba), 320, 200)


@pytest.mark.parametrize("edge", ["left", "right", "top", "bottom"])
def test_one_pixel_outward_edge_shift_is_rejected(edge):
    rgba = frame()
    if edge == "left":
        for y in range(69, 131):
            rgba[(y * 320 + 112) * 4 : (y * 320 + 113) * 4] = bytes(4)
            rgba[(y * 320 + 111) * 4 : (y * 320 + 112) * 4] = bytes((255, 0, 0, 129))
    elif edge == "right":
        for y in range(69, 131):
            rgba[(y * 320 + 207) * 4 : (y * 320 + 208) * 4] = bytes(4)
            rgba[(y * 320 + 208) * 4 : (y * 320 + 209) * 4] = bytes((255, 0, 0, 129))
    elif edge == "top":
        for x in range(113, 207):
            rgba[(68 * 320 + x) * 4 : (68 * 320 + x + 1) * 4] = bytes(4)
            rgba[(67 * 320 + x) * 4 : (67 * 320 + x + 1) * 4] = bytes((255, 0, 0, 129))
    else:
        for x in range(113, 207):
            rgba[(131 * 320 + x) * 4 : (131 * 320 + x + 1) * 4] = bytes(4)
            rgba[(132 * 320 + x) * 4 : (132 * 320 + x + 1) * 4] = bytes((255, 0, 0, 129))
    with pytest.raises(ValueError, match="outer antialias band"):
        validate_alpha_pixels(bytes(rgba), 320, 200)


@pytest.mark.parametrize("alpha", [127, 129])
def test_original_geometry_retains_declared_alpha_tolerance(alpha):
    rgba = frame()
    for y in range(68, 132):
        for x in range(112, 208):
            rgba[(y * 320 + x) * 4 + 3] = alpha
    validate_alpha_pixels(bytes(rgba), 320, 200)


def test_edge_coverage_preserves_declared_antialias_band():
    rgba = frame()
    for y in range(69, 131):
        for x in (111, 112):
            rgba[(y * 320 + x) * 4 : (y * 320 + x + 1) * 4] = bytes((255, 0, 0, 64))
    validate_alpha_pixels(bytes(rgba), 320, 200)


@pytest.mark.parametrize("geometry", [(319, 200), (320, 199), (640, 400)])
def test_oracle_rejects_geometry_substitution(geometry):
    with pytest.raises(ValueError):
        validate_alpha_pixels(bytes(frame()), *geometry)
