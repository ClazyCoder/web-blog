"""Decode icon files without trusting filenames, browser MIME types, or SVG markup."""
from io import BytesIO
import re
from xml.etree import ElementTree as ET

from PIL import Image, ImageOps, ImageSequence

MAX_ICON_BYTES = 2 * 1024 * 1024
MAX_SVG_BYTES = 128 * 1024
_SVG_NS = "http://www.w3.org/2000/svg"
_SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_COLOR = r"(?:#[a-fA-F0-9]{3,8}|[a-zA-Z]{1,24}|rgba?\([0-9.,% ]+\))"
_ATTRIBUTES = {
    **{attr: _NUMBER + r"(?:px|%)?" for attr in (
        "width", "height", "x", "y", "cx", "cy", "r", "rx", "ry", "x1", "x2", "y1", "y2",
        "opacity", "stroke-opacity", "fill-opacity", "stroke-width", "stroke-miterlimit",
        "stroke-dashoffset",
    )},
    "viewBox": rf"{_NUMBER}(?:[ ,]+{_NUMBER}){{3}}",
    "shape-rendering": r"auto|optimizeSpeed|crispEdges|geometricPrecision",
    "preserveAspectRatio": r"none|x(?:Min|Mid|Max)Y(?:Min|Mid|Max)(?: (?:meet|slice))?",
    "d": r"[MmZzLlHhVvCcSsQqTtAaEe0-9., +\-]+",
    "points": r"[0-9.,Ee +\-]+",
    "transform": r"(?:(?:translate|rotate|scale|matrix|skewX|skewY)\([0-9.,Ee +\-]+\)[ ,]*)+",
    "fill": _COLOR,
    "stroke": _COLOR,
    "color": _COLOR,
    "stroke-dasharray": r"none|[0-9., +\-]+",
    "stroke-linecap": r"butt|round|square",
    "stroke-linejoin": r"miter|round|bevel",
    "fill-rule": r"evenodd|nonzero",
    "clip-rule": r"evenodd|nonzero",
}


def _geometry_svg(data: bytes) -> bytes:
    if len(data) > MAX_SVG_BYTES:
        raise ValueError("SVG 아이콘은 128 KiB 이하여야 합니다.")
    # Decode as UTF-8 before parsing. Disallow DTDs, entities, stylesheets and CDATA.
    text = data.decode("utf-8-sig").strip()
    text = re.sub(r"^<\?xml\s+[^?]*\?>", "", text, count=1)
    if "<!" in text or "<?" in text or "\0" in text:
        raise ValueError("SVG 선언 및 외부 참조는 사용할 수 없습니다.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise ValueError("올바른 SVG 파일이 필요합니다.") from None

    # Rebuild the tree rather than persisting any user-provided XML or namespaces.
    count = 0
    has_shape = False

    def build(node: ET.Element, depth: int) -> ET.Element:
        nonlocal count, has_shape
        count += 1
        if depth > 16 or count > 1024:
            raise ValueError("SVG 요소가 너무 많거나 중첩이 깊습니다.")
        tag = node.tag.removeprefix(f"{{{_SVG_NS}}}")
        if tag not in ({"svg"} if depth == 0 else _SHAPES | {"g"}):
            raise ValueError("SVG는 기본 도형과 그룹만 지원합니다.")
        if (node.text or "").strip() or (node.tail or "").strip():
            raise ValueError("SVG 내부에 텍스트를 넣을 수 없습니다.")
        has_shape |= tag in _SHAPES
        output = ET.Element(tag, {"xmlns": _SVG_NS} if depth == 0 else {})
        for key, value in node.attrib.items():
            value = value.strip()
            if key not in _ATTRIBUTES or not re.fullmatch(_ATTRIBUTES[key], value, re.ASCII):
                raise ValueError("허용되지 않은 SVG 속성 또는 속성값입니다.")
            output.set(key, value)
        for child in node:
            output.append(build(child, depth + 1))
        return output

    clean = ET.tostring(build(root, 0), encoding="utf-8")
    if not has_shape or len(clean) > MAX_SVG_BYTES:
        raise ValueError("도형을 포함한 128 KiB 이하의 SVG가 필요합니다.")
    return clean


def _raster_icon(data: bytes) -> tuple[bytes, str]:
    formats = ("PNG", "JPEG", "WEBP", "GIF")
    out = BytesIO()
    with Image.open(BytesIO(data), formats=formats) as probe:
        if max(probe.size) > 2048:
            raise ValueError()
        probe.verify()
    with Image.open(BytesIO(data), formats=formats) as source:
        if source.format == "GIF":
            frames, durations = [], []
            total_pixels = 0
            options = {"loop": source.info["loop"]} if "loop" in source.info else {}
            for frame in ImageSequence.Iterator(source):
                total_pixels += frame.width * frame.height
                if len(frames) >= 120 or max(frame.size) > 2048 or total_pixels > 16_000_000:
                    raise ValueError()
                durations.append(frame.info.get("duration", 0))
                decoded = frame.convert("RGBA")
                decoded.info.clear()
                frames.append(decoded)
            frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:],
                           duration=durations, disposal=2, **options)
            return out.getvalue(), "image/gif"
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError()
        image = ImageOps.exif_transpose(source).convert("RGBA")
        image.info.clear()
        image.save(out, format="PNG")
        return out.getvalue(), "image/png"


def prepare_icon(data: bytes) -> tuple[bytes, str]:
    """Produce self-contained bytes safe to persist or present for approval."""
    if not data or len(data) > MAX_ICON_BYTES:
        raise ValueError("아이콘 파일은 2 MiB 이하여야 합니다.")
    if data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
        return _geometry_svg(data), "image/svg+xml"
    try:
        normalized, mime = _raster_icon(data)
    except Exception:
        raise ValueError("2048×2048 이하의 PNG, JPEG, WebP 또는 GIF 파일이 필요합니다.") from None
    if len(normalized) > MAX_ICON_BYTES:
        raise ValueError("변환 후 아이콘 크기가 2 MiB를 초과합니다.")
    return normalized, mime
