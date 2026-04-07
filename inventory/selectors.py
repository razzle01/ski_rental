from decimal import Decimal, InvalidOperation

from django.db.models import Q

from .models import InventoryItem


def _matches_query(item, query):
    query_text = query.casefold()
    kind_display = item.get_kind_display()
    return (
        query_text in (item.kind or '').casefold()
        or query_text in (kind_display or '').casefold()
        or query_text in (item.brand or '').casefold()
        or query_text in (item.model or '').casefold()
        or query_text in (item.size or '').casefold()
    )


def get_filtered_inventory(params):
    queryset = InventoryItem.objects.all()

    kind = (params.get('kind') or '').strip()
    if kind in {code for code, _label in InventoryItem.TYPE_CHOICES}:
        queryset = queryset.filter(kind=kind)

    sex = (params.get('sex') or '').strip()
    if sex in {code for code, _label in InventoryItem.SEX_CHOICES}:
        queryset = queryset.filter(sex=sex)

    price_min = (params.get('price_min') or '').strip()
    if price_min:
        try:
            queryset = queryset.filter(price_day__gte=Decimal(price_min))
        except (TypeError, ValueError, InvalidOperation):
            pass

    price_max = (params.get('price_max') or '').strip()
    if price_max:
        try:
            queryset = queryset.filter(price_day__lte=Decimal(price_max))
        except (TypeError, ValueError, InvalidOperation):
            pass

    status = (params.get('status') or '').strip()
    if status in {'available', 'rented', 'service', 'written_off'}:
        queryset = queryset.filter(status=status)

    query = (params.get('q') or '').strip()
    if query:
        matching_kind_codes = [
            code
            for code, label in InventoryItem.TYPE_CHOICES
            if query.casefold() in label.casefold() or query.casefold() in code.casefold()
        ]
        query_filter = (
            Q(kind__icontains=query)
            | Q(sex__icontains=query)
            | Q(brand__icontains=query)
            | Q(model__icontains=query)
            | Q(size__icontains=query)
        )
        if matching_kind_codes:
            query_filter |= Q(kind__in=matching_kind_codes)

        filtered_queryset = queryset.filter(query_filter).distinct()
        if filtered_queryset.exists():
            queryset = filtered_queryset
        else:
            # SQLite can be case-sensitive for Cyrillic; use fallback only when SQL returned nothing.
            matched_ids = [
                item.id
                for item in queryset.only('id', 'kind', 'brand', 'model', 'size')
                if _matches_query(item, query)
            ]
            queryset = queryset.filter(id__in=matched_ids)

    return queryset
