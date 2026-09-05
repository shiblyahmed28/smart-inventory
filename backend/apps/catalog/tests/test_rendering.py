import xml.dom.minidom as minidom

import pytest

from apps.catalog.models import Identifier
from apps.catalog.rendering import (
    MIN_MODULE_WIDTH_MM,
    BarcodeRenderError,
    render_barcode,
    render_qr,
)


def test_render_barcode_produces_well_formed_svg():
    svg = render_barcode("SPC000000123X", "CODE128")
    dom = minidom.parseString(svg)  # raises if malformed
    assert dom.documentElement.tagName == "svg"
    assert "viewBox" in svg


def test_render_barcode_below_module_width_floor_raises():
    with pytest.raises(BarcodeRenderError):
        render_barcode("SPC000000123X", "CODE128", module_width_mm=0.1)


def test_render_barcode_at_floor_succeeds():
    svg = render_barcode("SPC000000123X", "CODE128", module_width_mm=MIN_MODULE_WIDTH_MM)
    minidom.parseString(svg)


def test_render_barcode_quiet_zone_present_in_viewbox():
    module_width_mm = 0.4
    svg = render_barcode("SPC000000123X", "CODE128", module_width_mm=module_width_mm)
    view_box = svg.split('viewBox="')[1].split('"')[0]
    _, _, width, _ = view_box.split()
    # Bare code (no quiet zone) for 13 chars of Code128 would be far
    # narrower; the rendered width must include the 10x-module quiet zone
    # on both sides, i.e. be at least 20 modules wider than a zero-quiet-zone
    # rendering could ever be.
    assert float(width) > 20 * module_width_mm


def test_render_barcode_unsupported_symbology_raises():
    with pytest.raises(BarcodeRenderError):
        render_barcode("VALUE", "PDF417")


def test_render_generated_identifier_as_ean13_raises():
    with pytest.raises(BarcodeRenderError):
        render_barcode("400638133393", "EAN13", source=Identifier.GENERATED)


def test_render_manual_identifier_as_ean13_succeeds():
    svg = render_barcode("4006381333931", "EAN13", source=Identifier.MANUAL)
    minidom.parseString(svg)


def test_ean13_checksum_validates():
    with pytest.raises(BarcodeRenderError):
        render_barcode("4006381333939", "EAN13", source=Identifier.MANUAL)


def test_render_generated_identifier_as_upca_raises():
    with pytest.raises(BarcodeRenderError):
        render_barcode("012345678905", "UPCA", source=Identifier.GENERATED)


def test_render_qr_produces_well_formed_svg():
    svg = render_qr("SPC000000123X")
    minidom.parseString(svg)


def test_render_qr_respects_requested_size():
    svg = render_qr("SPC000000123X", size_mm=30.0)
    width = svg.split('width="')[1].split("mm")[0]
    assert abs(float(width) - 30.0) < 0.1


def test_render_qr_unsupported_ecc_level_raises():
    with pytest.raises(BarcodeRenderError):
        render_qr("SPC000000123X", ecc_level="Z")


def test_render_barcode_include_text_false_omits_text_element():
    svg = render_barcode("SPC000000123X", "CODE128", include_text=False)
    minidom.parseString(svg)
    assert "<text" not in svg


def test_render_barcode_include_text_true_by_default():
    svg = render_barcode("SPC000000123X", "CODE128")
    assert "<text" in svg
    assert "SPC000000123X" in svg
