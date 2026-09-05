from rest_framework.routers import DefaultRouter

from apps.locations.views import LocationViewSet, WarehouseViewSet

router = DefaultRouter()
router.register("warehouses", WarehouseViewSet, basename="warehouse")
router.register("locations", LocationViewSet, basename="location")

urlpatterns = router.urls
