"""Bounded PNG admission for the reviewed CPU render output, not color management."""

import struct
import zlib


def validate_render_png(data: bytes) -> dict:
    if not 0 < len(data) <= 8 * 1024 * 1024 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("render must be a PNG of at most8MiB")
    offset, header, compressed, kinds = 8, None, bytearray(), []
    text_bytes, text_count, idat_closed = 0, 0, False
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError("truncated PNG chunk")
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 12 + length
        if end > len(data):
            raise ValueError("truncated PNG payload")
        payload = data[offset + 8 : end - 4]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != struct.unpack_from(">I", data, end - 4)[0]:
            raise ValueError("PNG CRC mismatch")
        if kind not in {b"IHDR", b"IDAT", b"IEND", b"sRGB", b"pHYs", b"gAMA", b"cHRM", b"tEXt"}:
            raise ValueError("PNG capability outside reviewed render profile")
        if not kinds and kind != b"IHDR":
            raise ValueError("PNG must start with IHDR")
        if b"IDAT" in kinds and kind != b"IDAT":
            idat_closed = True
        if kind == b"IHDR":
            if header is not None or length != 13:
                raise ValueError("invalid PNG IHDR")
            header = struct.unpack(">IIBBBBB", payload)
        elif kind == b"IDAT":
            if idat_closed:
                raise ValueError("PNG IDAT chunks must be consecutive")
            compressed.extend(payload)
        elif kind == b"tEXt":
            text_count += 1
            text_bytes += length
            keyword, separator, _ = payload.partition(b"\0")
            if (
                not separator
                or not 1 <= len(keyword) <= 79
                or length > 4096
                or text_count > 16
                or text_bytes > 16384
                or keyword.strip() != keyword
                or b"  " in keyword
                or any(byte < 32 or 127 <= byte <= 160 for byte in keyword)
            ):
                raise ValueError("PNG text metadata exceeds reviewed bounds")
        elif kind in {b"sRGB", b"pHYs", b"gAMA", b"cHRM"}:
            expected = {b"sRGB": 1, b"pHYs": 9, b"gAMA": 4, b"cHRM": 32}[kind]
            if length != expected:
                raise ValueError("invalid PNG metadata length")
        kinds.append(kind)
        offset = end
        if kind == b"IEND":
            if length or end != len(data):
                raise ValueError("invalid PNG end")
            break
    if header is None or kinds[-1:] != [b"IEND"] or b"IDAT" not in kinds:
        raise ValueError("incomplete PNG")
    width, height, depth, color, compression, filtering, interlace = header
    if (
        not 1 <= width <= 1024
        or not 1 <= height <= 1024
        or (depth, color, compression, filtering, interlace) not in {(8, 2, 0, 0, 0), (8, 6, 0, 0, 0)}
    ):
        raise ValueError("only static RGB8/RGBA8 render of at most1024px is admitted")
    stride = width * (3 if color == 2 else 4) + 1
    expected = stride * height
    try:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(bytes(compressed), expected + 1)
    except zlib.error as exc:
        raise ValueError("invalid PNG data") from exc
    if (
        len(raw) != expected
        or not decoder.eof
        or decoder.unused_data
        or decoder.unconsumed_tail
        or any(raw[row * stride] > 4 for row in range(height))
    ):
        raise ValueError("PNG decoded frame differs from its declared bounded shape")
    return {"width": width, "height": height, "color_type": color, "bit_depth": depth}
