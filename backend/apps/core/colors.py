import re

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

WCAG_AA_NORMAL_TEXT = 4.5


def is_hex_color(value):
    return isinstance(value, str) and bool(HEX_RE.match(value))


def _linearize(channel_255):
    c = channel_255 / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color):
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linearize(r) + 0.7152 * _linearize(g) + 0.0722 * _linearize(b)


def contrast_ratio(hex_a, hex_b):
    l1, l2 = relative_luminance(hex_a), relative_luminance(hex_b)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)
