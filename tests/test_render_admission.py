import struct
import zlib
from pathlib import Path

import pytest

from dcc_mcp_effectcraft.image import validate_render_png


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png(width=1, height=1, color=6, data=None, metadata=b""):
    raw = data if data is not None else b"\0\xff\0\0\x80" * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, 0))
        + metadata
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def test_original_qualified_alpha_png_and_simple_rgba_frame_are_admitted():
    info = validate_render_png((Path(__file__).parent / "fixtures/static-alpha.png").read_bytes())
    assert info == {"width": 320, "height": 200, "color_type": 6, "bit_depth": 8}
    assert validate_render_png(png())["color_type"] == 6


@pytest.mark.parametrize(
    "raw",
    [
        b"PNG",
        png(width=1025),
        png(color=3),
        png(data=b"\0"),
        png(metadata=chunk(b"iCCP", b"profile")),
        png(metadata=chunk(b"tEXt", b"\0title")),
        png(metadata=chunk(b"tEXt", b"Title\0" + b"a" * 4096)),
        png(metadata=chunk(b"sRGB", b"too long")),
        png() + b"trailing",
        png()[:-1] + b"x",
    ],
)
def test_malformed_or_unreviewed_render_files_cannot_be_published(raw):
    with pytest.raises(ValueError):
        validate_render_png(raw)
