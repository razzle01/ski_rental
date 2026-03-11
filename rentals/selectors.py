from datetime import datetime
from django.db.models import Q
from django.utils import timezone

from customers.search_utils import customer_matches_query, normalize_digits

from .models import Rental


def _parse_datetime(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None

    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def get_filtered_rentals(params):
    queryset = Rental.objects.select_related('customer').order_by('-created_at')

    status = params.get('status')
    if status in {'open', 'closed', 'cancelled'}:
        queryset = queryset.filter(status=status)

    deposit_type = params.get('deposit_type')
    if deposit_type in {'passport', 'driver_license', 'other'}:
        queryset = queryset.filter(deposit_type=deposit_type)

    start_from = _parse_datetime(params.get('start_from'))
    if start_from:
        queryset = queryset.filter(start_at__gte=start_from)

    start_to = _parse_datetime(params.get('start_to'))
    if start_to:
        queryset = queryset.filter(start_at__lte=start_to)

    end_from = _parse_datetime(params.get('end_from'))
    if end_from:
        queryset = queryset.filter(end_at__gte=end_from)

    end_to = _parse_datetime(params.get('end_to'))
    if end_to:
        queryset = queryset.filter(end_at__lte=end_to)

    query = (params.get('q') or '').strip()
    if query:
        digits_query = normalize_digits(query)
        query_filter = (
            Q(customer__name__icontains=query)
            | Q(customer__phone__icontains=query)
            | Q(customer__phone_code__icontains=query)
        )
        if digits_query:
            query_filter |= Q(customer__phone__contains=digits_query)

        filtered_queryset = queryset.filter(query_filter).distinct()
        if filtered_queryset.exists():
            queryset = filtered_queryset
        else:
            # SQLite can be case-sensitive for Cyrillic; use fallback only when SQL returned nothing.
            matched_ids = [
                rental.id
                for rental in queryset.only(
                    'id',
                    'customer__name',
                    'customer__phone',
                    'customer__phone_code',
                )
                if customer_matches_query(rental.customer, query, digits_query)
            ]
            queryset = queryset.filter(id__in=matched_ids)

    return queryset
