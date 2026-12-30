"""Read only gallery images already loaded by the page, including extensionless CDN responses."""

import re
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

# A preview thumbnail route contains an encoded public page URL. Never request
# its embedded target, synthesize another URL or turn the reader into a proxy.
PREVIEW = re.compile(
    r"https://[a-zA-Z0-9.-]{3,200}/https%3A%2F%2F[a-zA-Z0-9.-]{3,200}(?:%2F[a-zA-Z0-9_.-]{0,160}){0,12}/showcase"
)
TEMPLATE = re.compile(rb"https://[a-zA-Z0-9.-]{3,200}/(?=\$\{encodeURIComponent\()")
SVG = "{http://www.w3.org/2000/svg}"
NUMBER = re.compile(r"[0-9. -]{1,64}")
COLOR = re.compile(r"none|#[\da-fA-F]{3,8}")
PATH = re.compile(r"[ MmLlHhVvCcSsQqTtAaZz0-9.,+Ee\t\n\r-]{1,24000}")


def public_preview(url):
    return len(url) <= 1024 and ".." not in url and bool(PREVIEW.fullmatch(url))


def declared_previews(doc, candidates):
    """Intersect completed public images with actual <img src> declarations."""
    if not candidates:
        return set()
    matches = set()

    class Images(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "img":
                src = next((v for k, v in attrs if k == "src"), None)
                if src in candidates:
                    matches.add(src)

    try:
        parser = Images()
        parser.feed(doc)
        parser.close()
    except (ValueError, AssertionError):
        # Malformed input must not make a text or script URL eligible.
        return set()
    return matches


def vector_preview(data):
    """The image service can return its own placeholder. Keep only SVG path geometry."""
    if len(data) > 64_000 or b"<!" in data or b"<?" in data or b"\x00" in data:
        return None
    try:
        root = ET.fromstring(data)
        if root.tag != SVG + "svg" or not all(
            32 <= int(root.get(k, "0")) <= 4096 for k in ("width", "height")
        ):
            return None

        def clean(el, depth):
            if depth > 8 or (el.text or "").strip() or (el.tail or "").strip():
                raise ValueError
            name = el.tag.removeprefix(SVG)
            if el.tag != SVG + name or (depth and name not in ("g", "path")):
                raise ValueError
            fields = {"fill": COLOR, "fill-rule": re.compile("evenodd|nonzero")}
            if not depth:
                fields.update(
                    dict.fromkeys(
                        ("width", "height", "viewBox", "version", "x", "y"), NUMBER
                    )
                )
            elif name == "path":
                fields["d"] = PATH
            if not all(
                key in fields and fields[key].fullmatch(v)
                for key, v in el.attrib.items()
            ):
                raise ValueError
            node = ET.Element(name, dict(el.attrib))
            if not depth:
                node.set("xmlns", SVG[1:-1])
            for child in el:
                node.append(clean(child, depth + 1))
            return node

        image = clean(root, 0)
        if image.find(".//path") is not None:
            return ET.tostring(image, encoding="utf-8")
    except (ET.ParseError, ValueError):
        pass
    return None
