"""Label sheet PDF generation (P1.6).

Builds one multi-page HTML document — one absolutely-positioned `.label` div
per grid cell, one `.page` div per sheet — and renders it with WeasyPrint.
`start_offset` leaves the first N grid positions blank so a partially used
physical sheet can be fed back through the printer.
"""

import math
from pathlib import Path

from django.contrib.staticfiles import finders
from django.utils.html import escape

from apps.catalog import identifiers as identifier_service
from apps.catalog.models import PAGE_SIZES_MM, Identifier, Item, LabelTemplate
from apps.catalog.rendering import render_barcode
from apps.core.i18n import t

# Built with plain string formatting rather than Django's template engine —
# deliberately, not for performance: Django's test Client instruments every
# Template.render() call (for assertTemplateUsed) by deep-copying the
# render Context, and that copy is broken under this project's Python/Django
# combination (Django 5.1's Context.__copy__ vs. Python 3.14's copy.copy),
# turning every API test that printed a label sheet into an unrelated
# AttributeError. Plain string building sidesteps that signal entirely.
_PAGE_CSS_TEMPLATE = """
  @font-face {{
    font-family: 'Noto Sans Bengali';
    src: url('{bengali_font_url}') format('woff2');
    font-weight: 400;
    font-style: normal;
  }}
  @font-face {{
    font-family: 'Noto Sans Bengali';
    src: url('{latin_font_url}') format('woff2');
    font-weight: 400;
    font-style: normal;
    unicode-range: U+0000-00FF;
  }}
  @page {{
    size: {page_width_mm}mm {page_height_mm}mm;
    margin: 0;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: 'Noto Sans Bengali', 'DejaVu Sans', sans-serif;
    color: #000;
  }}
  .page {{
    position: relative;
    width: {page_width_mm}mm;
    height: {page_height_mm}mm;
    page-break-after: always;
  }}
  .page:last-child {{ page-break-after: avoid; }}
  .label {{
    position: absolute;
    width: {label_width_mm}mm;
    height: {label_height_mm}mm;
    overflow: hidden;
    padding: 1mm 2mm;
    text-align: center;
  }}
  .label .name {{
    font-size: 7pt;
    line-height: 1.15em;
    max-height: 2.3em;
    overflow: hidden;
  }}
  .label .category, .label .sku, .label .price, .label .code-text {{
    font-family: 'IBM Plex Mono', 'DejaVu Sans Mono', monospace;
    font-size: 6pt;
  }}
  .label .code-text {{
    font-size: 6.5pt;
    letter-spacing: 0.3pt;
    margin-top: 0.5mm;
  }}
  .label .barcode-row {{ margin-top: 0.5mm; }}
  .label .barcode-row svg {{ display: inline-block; }}
"""


def _render_label_cell_html(cell, template: LabelTemplate, show_price: bool) -> str:
    rows = []
    if template.show_name:
        rows.append(f'<div class="name">{escape(cell["name"])}</div>')
    if template.show_category:
        rows.append(f'<div class="category">{escape(cell["category_name"])}</div>')
    rows.append(f'<div class="barcode-row">{cell["barcode_svg"]}</div>')
    rows.append(f'<div class="code-text">{escape(cell["code_text"])}</div>')
    if template.show_sku:
        rows.append(f'<div class="sku">{escape(cell["item"].sku)}</div>')
    if show_price and cell["item"].standard_cost is not None:
        rows.append(f'<div class="price">৳ {escape(str(cell["item"].standard_cost))}</div>')
    return (
        f'<div class="label" style="left: {cell["x"]}mm; top: {cell["y"]}mm;">'
        + "".join(rows)
        + "</div>"
    )


def _font_file_uri(static_relative_path: str) -> str:
    absolute_path = finders.find(static_relative_path)
    if not absolute_path:
        raise FileNotFoundError(f"Static font not found: {static_relative_path}")
    return Path(absolute_path).as_uri()


def _resolve_or_issue_barcode(item: Item, *, user, auto_issued: list) -> str:
    active = (
        item.identifiers.filter(kind=Identifier.BARCODE, valid_to__isnull=True)
        .order_by("-is_primary")
        .first()
    )
    if active is None:
        active = identifier_service.issue_barcode(item, user=user)
        auto_issued.append(item)
    return active.value


def build_label_sheet_html(
    template: LabelTemplate,
    item_copies,
    start_offset: int = 0,
    *,
    user,
    show_price: bool | None = None,
) -> tuple[str, list]:
    """Returns (html_string, auto_issued_items). `item_copies` is an iterable
    of (Item, copies) pairs. `show_price` overrides template.show_price —
    the caller (the API view) is what knows whether the requesting user has
    core.view_costs.
    """
    if show_price is None:
        show_price = template.show_price

    auto_issued: list[Item] = []
    flat_items = [item for item, copies in item_copies for _ in range(copies)]

    barcode_value_by_item_id = {}
    for item in {i.id: i for i in flat_items}.values():
        barcode_value_by_item_id[item.id] = _resolve_or_issue_barcode(
            item, user=user, auto_issued=auto_issued
        )

    per_page = template.labels_per_page
    cells = [None] * start_offset + list(flat_items)
    while len(cells) % per_page != 0:
        cells.append(None)
    pages = [cells[i : i + per_page] for i in range(0, len(cells), per_page)]

    module_width_mm = float(template.module_width_mm)
    barcode_height_mm = float(template.barcode_height_mm)

    page_rows = []
    for page in pages:
        page_cells = []
        for idx, item in enumerate(page):
            col = idx % template.columns
            row = idx // template.columns
            x = template.margin_left_mm + col * (template.label_width_mm + template.gutter_x_mm)
            y = template.margin_top_mm + row * (template.label_height_mm + template.gutter_y_mm)
            if item is None:
                continue
            code_value = barcode_value_by_item_id[item.id]
            barcode_svg = render_barcode(
                code_value,
                template.barcode_symbology,
                module_width_mm=module_width_mm,
                height_mm=barcode_height_mm,
                include_text=False,
            )
            page_cells.append(
                {
                    "x": x,
                    "y": y,
                    "item": item,
                    "barcode_svg": barcode_svg,
                    "code_text": code_value,
                    "name": t(item.name_i18n),
                    "category_name": t(item.category.name_i18n),
                }
            )
        page_rows.append(page_cells)

    page_width_mm, page_height_mm = PAGE_SIZES_MM[template.page_size]

    css = _PAGE_CSS_TEMPLATE.format(
        bengali_font_url=_font_file_uri("fonts/noto-sans-bengali-400-normal-bengali.woff2"),
        latin_font_url=_font_file_uri("fonts/noto-sans-bengali-400-normal-latin.woff2"),
        page_width_mm=page_width_mm,
        page_height_mm=page_height_mm,
        label_width_mm=template.label_width_mm,
        label_height_mm=template.label_height_mm,
    )

    pages_html = []
    for page_cells in page_rows:
        cells_html = "".join(
            _render_label_cell_html(cell, template, show_price) for cell in page_cells
        )
        pages_html.append(f'<div class="page">{cells_html}</div>')

    html_string = (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        f"<style>{css}</style></head><body>{''.join(pages_html)}</body></html>"
    )
    return html_string, auto_issued


def build_label_sheet_pdf(
    template: LabelTemplate,
    item_copies,
    start_offset: int = 0,
    *,
    user,
    show_price: bool | None = None,
) -> tuple[bytes, list]:
    from weasyprint import HTML

    html_string, auto_issued = build_label_sheet_html(
        template, item_copies, start_offset, user=user, show_price=show_price
    )
    pdf_bytes = HTML(string=html_string).write_pdf()
    return pdf_bytes, auto_issued


def page_count_for(template: LabelTemplate, total_copies: int, start_offset: int = 0) -> int:
    per_page = template.labels_per_page
    return math.ceil((start_offset + total_copies) / per_page) if total_copies else 0
