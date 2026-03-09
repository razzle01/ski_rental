from django.db.models import Q

from .models import InventoryItem


def get_filtered_inventory(params):
    queryset = InventoryItem.objects.all()

    status = (params.get('status') or '').strip()
    if status in {'available', 'rented', 'service'}:
        queryset = queryset.filter(status=status)

    query = (params.get('q') or '').strip()
    if query:
        queryset = queryset.filter(
            Q(kind__icontains=query)
            | Q(brand__icontains=query)
            | Q(size__icontains=query)
        )

    return queryset
