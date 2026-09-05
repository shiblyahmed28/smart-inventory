import subprocess
import tempfile
from pathlib import Path

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import translation
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog import identifiers as identifier_service
from apps.catalog import imports as catalog_imports
from apps.catalog.labels import build_label_sheet_pdf
from apps.catalog.models import (
    Category,
    CustomFieldDefinition,
    Identifier,
    Item,
    ItemPackaging,
    LabelTemplate,
    UoM,
)
from apps.catalog.serializers import (
    CategorySerializer,
    CustomFieldDefinitionSerializer,
    IdentifierSerializer,
    ItemPackagingSerializer,
    ItemSerializer,
    LabelTemplateSerializer,
    UoMSerializer,
)
from apps.core.permissions import RequiresManageCatalog

# Categories and Items are GLOBAL — the catalog is not warehouse-scoped
# (CLAUDE.md §5: Item has no WAREHOUSE_PATH). ScopedViewMixin is deliberately
# NOT applied to any viewset in this module. This is not an oversight.
# UoM has no is_active/soft-delete concept (not in the P1.1 model), and a
# hard DELETE while in use would surface as an unhandled ProtectedError, so
# DELETE is simply not exposed for it. Category, Item and Identifier below
# DO allow DELETE — perform_destroy turns it into a soft delete / retire.
NO_DELETE_METHODS = ["get", "post", "put", "patch", "head", "options"]


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all().order_by("path")
    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated, RequiresManageCatalog]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at", "updated_by"])


class UoMViewSet(viewsets.ModelViewSet):
    queryset = UoM.objects.all().order_by("category", "ratio_to_base")
    serializer_class = UoMSerializer
    permission_classes = [IsAuthenticated, RequiresManageCatalog]
    http_method_names = NO_DELETE_METHODS


class ItemPackagingViewSet(viewsets.ModelViewSet):
    queryset = ItemPackaging.objects.all().order_by("item", "name_i18n")
    serializer_class = ItemPackagingSerializer
    permission_classes = [IsAuthenticated, RequiresManageCatalog]


class CustomFieldDefinitionViewSet(viewsets.ModelViewSet):
    queryset = CustomFieldDefinition.objects.all()
    serializer_class = CustomFieldDefinitionSerializer
    permission_classes = [IsAuthenticated, RequiresManageCatalog]


class IdentifierViewSet(viewsets.ModelViewSet):
    queryset = Identifier.objects.all().order_by("-created_at")
    serializer_class = IdentifierSerializer
    permission_classes = [IsAuthenticated, RequiresManageCatalog]

    def perform_create(self, serializer):
        serializer.save(issued_by=self.request.user)

    def perform_destroy(self, instance):
        # "Retire" per CLAUDE.md §9 — never delete, so history and the
        # reissue-to-a-different-item path both keep working.
        identifier_service.retire_identifier(instance, user=self.request.user)


def _item_queryset_for_request(request):
    queryset = Item.objects.select_related("category", "base_uom").prefetch_related(
        "packagings", "identifiers"
    )

    params = request.query_params
    category_id = params.get("category")
    if category_id:
        category = get_object_or_404(Category, pk=category_id)
        queryset = queryset.filter(
            Q(category_id=category.id) | Q(category__path__startswith=f"{category.path}/")
        )

    tracking = params.get("tracking")
    if tracking:
        queryset = queryset.filter(tracking=tracking)

    is_active = params.get("is_active")
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active.lower() in ("1", "true", "yes"))

    for key, value in params.items():
        if key.startswith("cf_"):
            queryset = queryset.filter(**{f"custom_fields__{key[3:]}": value})

    search = params.get("search")
    if search:
        queryset = queryset.filter(
            Q(sku__icontains=search)
            | Q(name_i18n__en__icontains=search)
            | Q(name_i18n__bn__icontains=search)
            | Q(identifiers__value__icontains=search)
        ).distinct()

    return queryset


class ItemViewSet(viewsets.ModelViewSet):
    serializer_class = ItemSerializer
    permission_classes = [IsAuthenticated, RequiresManageCatalog]

    def get_queryset(self):
        return _item_queryset_for_request(self.request).order_by("sku")

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at", "updated_by"])

    @action(detail=True, methods=["post"], url_path="generate-barcode")
    def generate_barcode(self, request, pk=None):
        item = self.get_object()
        identifier = identifier_service.issue_barcode(item, user=request.user)
        return Response(IdentifierSerializer(identifier).data, status=201)


class LabelTemplateViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only: templates are seeded (P1.6) and edited via the admin, not
    a CRUD screen — the print UI (P1.10) only ever needs to list/pick one.
    """

    queryset = LabelTemplate.objects.filter(is_active=True).order_by("name")
    serializer_class = LabelTemplateSerializer
    permission_classes = [IsAuthenticated]


class CatalogImportView(APIView):
    """POST /api/catalog/import/ — dry run only, never writes."""

    permission_classes = [IsAuthenticated, RequiresManageCatalog]

    def post(self, request):
        file = request.FILES.get("file")
        if not file:
            return Response({"detail": "file is required."}, status=400)
        try:
            report = catalog_imports.dry_run(file)
        except catalog_imports.CatalogImportError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(report)


class CatalogImportConfirmView(APIView):
    """POST /api/catalog/import/confirm/ — applies a previously dry-run
    import, all-or-nothing, in one transaction.
    """

    permission_classes = [IsAuthenticated, RequiresManageCatalog]

    def post(self, request):
        token = request.data.get("token")
        filename = request.data.get("filename", "")
        if not token:
            return Response({"detail": "token is required."}, status=400)
        try:
            result = catalog_imports.confirm(token, user=request.user, filename=filename)
        except catalog_imports.CatalogImportError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(result)


class ResolveView(APIView):
    """GET /api/catalog/resolve/?value=<code> — the single lookup every
    scan path (Phase 2 onward) uses. Single indexed query via
    identifiers.resolve().
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        value = request.query_params.get("value", "")
        if not value:
            return Response({"detail": "value is required."}, status=400)

        item = identifier_service.resolve(value)
        if item is None:
            return Response({"detail": "No item matches this identifier."}, status=404)

        serializer = ItemSerializer(item, context={"request": request})
        return Response(serializer.data)


def _effective_show_price(template, user):
    return template.show_price and user.has_perm("core.view_costs")


def _parse_item_copies_from_body(payload):
    item_copies = []
    for entry in payload:
        item = get_object_or_404(Item, pk=entry.get("item_id"))
        copies = int(entry.get("copies", 1))
        if copies < 1:
            return None, Response(
                {"detail": f"copies must be >= 1 for item {item.sku}."}, status=400
            )
        item_copies.append((item, copies))
    return item_copies, None


class LabelSheetView(APIView):
    """POST /api/catalog/labels/ — renders and returns the label sheet PDF.

    Auto-issued barcodes (an item printed with no active BARCODE identifier
    gets one generated on the fly, per P1.6) are reported via the
    X-Auto-Issued-Skus response header rather than the JSON body, since the
    body here is the PDF itself.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        template = get_object_or_404(
            LabelTemplate, pk=request.data.get("template_id"), is_active=True
        )
        items_payload = request.data.get("items") or []
        if not items_payload:
            return Response({"detail": "items must be a non-empty list."}, status=400)

        item_copies, error_response = _parse_item_copies_from_body(items_payload)
        if error_response is not None:
            return error_response

        start_offset = int(request.data.get("start_offset", 0) or 0)
        show_price = _effective_show_price(template, request.user)

        # Item names are rendered server-side (WeasyPrint, not the browser),
        # so the label sheet has no other way to know the caller's chosen
        # UI language than an explicit param — Accept-Language doesn't
        # reach here reliably (this is a POST from application code, not a
        # browser-negotiated content type), and an <img> preview request
        # can't set custom headers at all (see LabelSheetPreviewView below).
        lang = request.data.get("lang") or translation.get_language()
        with translation.override(lang):
            pdf_bytes, auto_issued = build_label_sheet_pdf(
                template, item_copies, start_offset, user=request.user, show_price=show_price
            )

        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="labels.pdf"'
        if auto_issued:
            response["X-Auto-Issued-Skus"] = ",".join(item.sku for item in auto_issued)
        return response


class LabelSheetPreviewView(APIView):
    """GET /api/catalog/labels/preview/ — PNG of page 1, for the print UI.

    Renders the same PDF as LabelSheetView and rasterizes only its first
    page via `pdftoppm` (poppler-utils — already a project dependency since
    Phase 0's PDF smoke test, see PHASE-0-LOG.md).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        template = get_object_or_404(
            LabelTemplate, pk=request.query_params.get("template_id"), is_active=True
        )

        item_ids = [
            int(value) for value in request.query_params.get("item_ids", "").split(",") if value
        ]
        copies_param = request.query_params.get("copies", "")
        copies_list = (
            [int(value) for value in copies_param.split(",") if value]
            if copies_param
            else [1] * len(item_ids)
        )
        if not item_ids or len(copies_list) != len(item_ids):
            return Response(
                {"detail": "item_ids and copies must be equal-length comma-separated lists."},
                status=400,
            )

        items_by_id = Item.objects.in_bulk(item_ids)
        item_copies = []
        for item_id, copies in zip(item_ids, copies_list, strict=True):
            item = items_by_id.get(item_id)
            if item is None:
                return Response({"detail": f"Unknown item_id {item_id}."}, status=400)
            item_copies.append((item, copies))

        start_offset = int(request.query_params.get("start_offset", 0) or 0)
        show_price = _effective_show_price(template, request.user)

        # See the matching comment in LabelSheetView.post — an <img> tag
        # can't set a custom Accept-Language header at all, so the preview
        # would otherwise always render in the browser's default locale
        # regardless of the language the user picked in the app.
        lang = request.query_params.get("lang") or translation.get_language()
        with translation.override(lang):
            pdf_bytes, _auto_issued = build_label_sheet_pdf(
                template, item_copies, start_offset, user=request.user, show_price=show_price
            )

        with tempfile.TemporaryDirectory() as tmp_dir:
            pdf_path = Path(tmp_dir) / "sheet.pdf"
            pdf_path.write_bytes(pdf_bytes)
            png_stem = Path(tmp_dir) / "preview"
            subprocess.run(
                [
                    "pdftoppm",
                    "-png",
                    "-r",
                    "150",
                    "-f",
                    "1",
                    "-l",
                    "1",
                    "-singlefile",
                    str(pdf_path),
                    str(png_stem),
                ],
                check=True,
            )
            png_bytes = png_stem.with_suffix(".png").read_bytes()

        return HttpResponse(png_bytes, content_type="image/png")
