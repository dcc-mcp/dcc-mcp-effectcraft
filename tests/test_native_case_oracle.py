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


@pytest.mark.parametrize("geometry", [(319, 200), (320, 199), (640, 400)])
def test_oracle_rejects_geometry_substitution(geometry):
    with pytest.raises(ValueError):
        validate_alpha_pixels(bytes(frame()), *geometry)
