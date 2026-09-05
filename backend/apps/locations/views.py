from collections import defaultdict

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import RequiresManageWarehouses
from apps.core.scoping import ScopedViewMixin
from apps.locations.models import Location, Warehouse
from apps.locations.serializers import LocationSerializer, WarehouseSerializer

NO_DELETE_METHODS = ["get", "post", "put", "patch", "head", "options"]


class WarehouseViewSet(ScopedViewMixin, viewsets.ModelViewSet):
    queryset = Warehouse.objects.all().order_by("code")
    serializer_class = WarehouseSerializer
    permission_classes = [IsAuthenticated, RequiresManageWarehouses]
    http_method_names = NO_DELETE_METHODS


class LocationViewSet(ScopedViewMixin, viewsets.ModelViewSet):
    queryset = Location.objects.all().order_by("path")
    serializer_class = LocationSerializer
    permission_classes = [IsAuthenticated, RequiresManageWarehouses]
    http_method_names = NO_DELETE_METHODS

    @action(detail=False, methods=["get"], url_path="tree")
    def tree(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        warehouse_id = request.query_params.get("warehouse")
        if warehouse_id:
            queryset = queryset.filter(warehouse_id=warehouse_id)

        locations = list(queryset)
        nodes = {
            loc.id: {**LocationSerializer(loc, context={"request": request}).data, "children": []}
            for loc in locations
        }
        children_of = defaultdict(list)
        for loc in locations:
            children_of[loc.parent_id].append(loc.id)

        def build(parent_id):
            return [
                {**nodes[child_id], "children": build(child_id)}
                for child_id in children_of.get(parent_id, [])
            ]

        return Response(build(None))
