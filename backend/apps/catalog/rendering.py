"""Barcode/QR rendering — CLAUDE.md §9: rendering is a view concern, always
from a stored Identifier value, never re-encoding business data into the
symbol itself.

Every parameter here exists because it affects whether a printed label
actually scans (P1.5's acceptance test is a real printer and a real
scanner, not a unit test) — see docs/phases/PHASE-1.md.
"""

import re
from decimal import Decimal

import barcode
import qrcode
import qrcode.image.svg as qr_svg
from barcode.writer import SVGWriter

from apps.catalog.models import Identifier

# 0.33mm / 13 mil is the generally-cited floor for the narrow bar (X-dimension)
# of a 1D symbol below which consumer laser/CCD scanners start failing
# reliably, especially once toner spread on cheap paper is added on top.
MIN_MODULE_WIDTH_MM = 0.33

# Code128 quiet zone: 10x the narrow module width, each side (GS1 general spec).
CODE128_QUIET_ZONE_MODULES = 10

# QR quiet zone, in modules, per the QR spec's minimum.
QR_QUIET_ZONE_MODULES = 4

MONO_FONT_STACK = "'IBM Plex Mono','DejaVu Sans Mono',monospace"

SUPPORTED_SYMBOLOGIES = ("CODE128", "CODE39", "EAN13", "UPCA")
# Allocated by GS1 to specific companies — CLAUDE.md §9 amendment forbids
# ever generating these; they're supported for reading/printing manufacturer
# codes only.
RENDER_ONLY_SYMBOLOGIES = ("EAN13", "UPCA")

_BARCODE_CLASS_NAMES = {
    "CODE128": "code128",
    "CODE39": "code39",
    "EAN13": "ean13",
    "UPCA": "upca",
}
# Digits the python-barcode class expects *excluding* its self-computed check
# digit, for the two checksum-bearing symbologies.
_CHECK_DIGIT_PAYLOAD_LENGTH = {"EAN13": 12, "UPCA": 11}

ECC_LEVELS = {
    "L": qrcode.constants.ERROR_CORRECT_L,
    "M": qrcode.constants.ERROR_CORRECT_M,
    "Q": qrcode.constants.ERROR_CORRECT_Q,
    "H": qrcode.constants.ERROR_CORRECT_H,
}


class BarcodeRenderError(ValueError):
    pass


def _add_viewbox_and_font(svg_text: str) -> str:
    """python-barcode's SVGWriter emits width/height in mm but no viewBox,
    and no font-family on its <text> element. Both are added by editing the
    serialized root tag directly rather than fighting the writer's callback
    API for two cosmetic/robustness additions.

    The viewBox is set to the *same* numeric value as width/height (both in
    mm), so the viewBox->viewport scale is exactly 1 — this cannot introduce
    a rescale, which matters because a rescaled barcode is an unscannable
    barcode.
    """
    start = svg_text.index("<svg")
    end = svg_text.index(">", start) + 1
    root_tag = svg_text[start:end]

    width = re.search(r'width="([\d.]+)mm"', root_tag).group(1)
    height = re.search(r'height="([\d.]+)mm"', root_tag).group(1)

    new_root_tag = root_tag[:-1] + f' viewBox="0 0 {width} {height}">'
    style_tag = f"<style>text{{font-family:{MONO_FONT_STACK};}}</style>"
    return svg_text[:start] + new_root_tag + style_tag + svg_text[end:]


def _build_checksummed_instance(barcode_class, symbology: str, value: str):
    """For EAN13/UPCA, python-barcode always (re)computes the trailing check
    digit from the payload it's given — it never validates one you pass in.
    If `value` already carries a check digit (its full stored length), we
    must confirm that check digit is actually correct before rendering,
    otherwise we would silently render a *different* code than the one on
    file, with no error raised.
    """
    payload_length = _CHECK_DIGIT_PAYLOAD_LENGTH[symbology]
    if len(value) == payload_length + 1:
        payload, given_check_digit = value[:payload_length], value[payload_length:]
        instance = barcode_class(payload, writer=SVGWriter())
        if str(instance)[-1] != given_check_digit:
            raise BarcodeRenderError(
                f"{symbology} value {value!r} fails its checksum — refusing to render a barcode "
                "that would not match the printed value."
            )
        return instance
    if len(value) == payload_length:
        return barcode_class(value, writer=SVGWriter())
    raise BarcodeRenderError(
        f"{symbology} value {value!r} must be {payload_length} or {payload_length + 1} digits."
    )


def render_barcode(
    value: str,
    symbology: str = "CODE128",
    *,
    module_width_mm: float = 0.4,
    height_mm: float = 15.0,
    source: str | None = None,
    include_text: bool = True,
) -> str:
    """Renders `value` as an SVG barcode. Raises BarcodeRenderError for an
    unscannable module width, an unsupported symbology, a checksum mismatch
    on EAN13/UPCA, or an attempt to render EAN13/UPCA for a GENERATED
    identifier (CLAUDE.md §9: those number spaces belong to GS1).

    `include_text=False` omits the baked-in human-readable <text> element.
    Real SVG renderers (browsers, a scanner-verification viewer) render it
    fine, but WeasyPrint's embedded-SVG support does not position <text>
    correctly — verified empirically while building P1.6's label sheets.
    Label-sheet HTML therefore renders bars-only SVGs here and lays out the
    human-readable code itself as ordinary HTML text, through WeasyPrint's
    real (and correct) text engine instead.
    """
    symbology = symbology.upper()
    if symbology not in SUPPORTED_SYMBOLOGIES:
        raise BarcodeRenderError(f"Unsupported symbology: {symbology}")

    if symbology in RENDER_ONLY_SYMBOLOGIES and source == Identifier.GENERATED:
        raise BarcodeRenderError(
            f"{symbology} is render-only for manufacturer-issued codes and must never be used "
            "for a GENERATED identifier."
        )

    if module_width_mm < MIN_MODULE_WIDTH_MM:
        raise BarcodeRenderError(
            f"module_width_mm={module_width_mm} is below the {MIN_MODULE_WIDTH_MM}mm (13 mil) "
            "floor — the label would not reliably scan on paper."
        )

    barcode_class = barcode.get_barcode_class(_BARCODE_CLASS_NAMES[symbology])
    if symbology in _CHECK_DIGIT_PAYLOAD_LENGTH:
        instance = _build_checksummed_instance(barcode_class, symbology, value)
    else:
        instance = barcode_class(value, writer=SVGWriter())

    quiet_zone_mm = module_width_mm * CODE128_QUIET_ZONE_MODULES
    svg_bytes = instance.render(
        writer_options={
            "module_width": module_width_mm,
            "module_height": height_mm,
            "quiet_zone": quiet_zone_mm,
            "font_size": 8,
            "text_distance": 3,
            "write_text": include_text,
        }
    )
    return _add_viewbox_and_font(svg_bytes.decode("utf-8"))


def render_qr(value: str, *, size_mm: float = 25.0, ecc_level: str = "M") -> str:
    """Renders `value` as an SVG QR code. ECC M and a 4-module quiet zone by
    default, per CLAUDE.md §9/P1.5.
    """
    ecc_level = ecc_level.upper()
    if ecc_level not in ECC_LEVELS:
        raise BarcodeRenderError(f"Unsupported QR error correction level: {ecc_level}")

    qr = qrcode.QRCode(
        error_correction=ECC_LEVELS[ecc_level],
        box_size=10,
        border=QR_QUIET_ZONE_MODULES,
    )
    qr.add_data(value)
    qr.make(fit=True)

    total_modules_across = qr.modules_count + 2 * qr.border
    # 10 of qrcode's internal box_size units = 1mm (library convention).
    qr.box_size = (Decimal(str(size_mm)) * 10 / total_modules_across).quantize(Decimal("0.001"))

    image = qr.make_image(image_factory=qr_svg.SvgPathImage)
    return image.to_string(encoding="unicode")
