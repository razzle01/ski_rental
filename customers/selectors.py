from datetime import date, datetime, time

from django.db.models import Q
from django.utils import timezone

from .models import Customer
from .search_utils import customer_matches_query, normalize_digits


def _parse_created_datetime(value, *, is_end=False):
    if not value:
        return None

    value = value.strip()
    try:
        if 'T' in value:
            dt = datetime.fromisoformat(value)
        else:
            d = date.fromisoformat(value)
            dt = datetime.combine(d, time.max if is_end else time.min)
    except ValueError:
        return None

    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def get_filtered_customers(params):
    queryset = Customer.objects.all().order_by('-created_at')

    country = (params.get('country') or '').strip()
    if country and country in {choice[0] for choice in Customer._meta.get_field('country').choices}:
        queryset = queryset.filter(country=country)

    created_from = _parse_created_datetime(params.get('created_from'), is_end=False)
    if created_from:
        queryset = queryset.filter(created_at__gte=created_from)

    created_to = _parse_created_datetime(params.get('created_to'), is_end=True)
    if created_to:
        queryset = queryset.filter(created_at__lte=created_to)

    query = (params.get('q') or '').strip()
    if query:
        digits_query = normalize_digits(query)
        query_filter = (
            Q(name__icontains=query)
            | Q(phone__icontains=query)
            | Q(phone_code__icontains=query)
        )
        if digits_query:
            query_filter |= Q(phone__contains=digits_query)

        filtered_queryset = queryset.filter(query_filter).distinct()
        if filtered_queryset.exists():
            queryset = filtered_queryset
        else:
            # SQLite can be case-sensitive for Cyrillic; use fallback only when SQL returned nothing.
            matched_ids = [
                customer.id
                for customer in queryset.only('id', 'name', 'phone', 'phone_code')
                if customer_matches_query(customer, query, digits_query)
            ]
            queryset = queryset.filter(id__in=matched_ids)

    return queryset
