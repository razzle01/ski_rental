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

    status = (params.get('status') or '').strip()
    if status in {'available', 'rented', 'service'}:
        queryset = queryset.filter(status=status)

    query = (params.get('q') or '').strip()
    if query:
        # SQLite may behave case-sensitive for Cyrillic; enforce robust case-insensitive search.
        matched_ids = [item.id for item in queryset if _matches_query(item, query)]
        queryset = queryset.filter(id__in=matched_ids)

    return queryset
