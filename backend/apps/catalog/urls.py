from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.catalog.views import (
    CatalogImportConfirmView,
    CatalogImportView,
    CategoryViewSet,
    CustomFieldDefinitionViewSet,
    IdentifierViewSet,
    ItemPackagingViewSet,
    ItemViewSet,
    LabelSheetPreviewView,
    LabelSheetView,
    LabelTemplateViewSet,
    ResolveView,
    UoMViewSet,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("uoms", UoMViewSet, basename="uom")
router.register("items", ItemViewSet, basename="item")
router.register("item-packagings", ItemPackagingViewSet, basename="item-packaging")
router.register("custom-field-definitions", CustomFieldDefinitionViewSet, basename="custom-field-definition")
router.register("identifiers", IdentifierViewSet, basename="identifier")
router.register("label-templates", LabelTemplateViewSet, basename="label-template")

urlpatterns = [
    path("labels/", LabelSheetView.as_view(), name="label-sheet"),
    path("labels/preview/", LabelSheetPreviewView.as_view(), name="label-sheet-preview"),
    path("resolve/", ResolveView.as_view(), name="resolve"),
    path("import/", CatalogImportView.as_view(), name="catalog-import"),
    path("import/confirm/", CatalogImportConfirmView.as_view(), name="catalog-import-confirm"),
    path("", include(router.urls)),
]
