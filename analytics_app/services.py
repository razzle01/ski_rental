from datetime import date, timedelta
from decimal import Decimal

from django.db import models
from django.db.models import Count, DecimalField, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from inventory.models import InventoryItem
from rentals.models import Rental


ZERO_DECIMAL = Decimal('0.00')


def get_dashboard_metrics():
    rentals_stats = Rental.objects.aggregate(
        revenue=Coalesce(
            Sum('total_price', filter=models.Q(status='closed', total_price__isnull=False)),
            Value(ZERO_DECIMAL),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        ),
        closed_rentals_count=Count('id', filter=models.Q(status='closed')),
        open_rentals_count=Count('id', filter=models.Q(status='open')),
    )

    revenue = rentals_stats['revenue'] or ZERO_DECIMAL
    closed_count = rentals_stats['closed_rentals_count'] or 0
    average_check = revenue / closed_count if closed_count else ZERO_DECIMAL

    inventory_stats = InventoryItem.objects.aggregate(
        available_count=Count('id', filter=models.Q(status='available')),
        rented_count=Count('id', filter=models.Q(status='rented')),
        service_count=Count('id', filter=models.Q(status='service')),
    )

    top_items = list(
        InventoryItem.objects.annotate(rentals_count=Count('rentalitem'))
        .filter(rentals_count__gt=0)
        .order_by('-rentals_count', 'id')[:100]
    )

    return {
        'revenue': revenue,
        'closed_rentals_count': closed_count,
        'average_check': average_check,
        'open_rentals_count': rentals_stats['open_rentals_count'] or 0,
        'inventory': {
            'available': inventory_stats['available_count'] or 0,
            'rented': inventory_stats['rented_count'] or 0,
            'service': inventory_stats['service_count'] or 0,
        },
        'top_items': top_items,
    }


def get_daily_revenue(days=14):
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)

    rows_by_day = {
        row['day']: row
        for row in Rental.objects.filter(
            status='closed',
            total_price__isnull=False,
            end_at__date__gte=start_date,
            end_at__date__lte=today,
        )
        .annotate(day=TruncDate('end_at'))
        .values('day')
        .annotate(
            revenue=Coalesce(
                Sum('total_price'),
                Value(ZERO_DECIMAL),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
            rentals_count=Count('id'),
        )
    }

    # Newest first: today, yesterday, ..., oldest day in the period.
    result = []
    for offset in range(days):
        day = today - timedelta(days=offset)
        row = rows_by_day.get(day, {})
        result.append({
            'date': day,
            'revenue': row.get('revenue', ZERO_DECIMAL),
            'rentals_count': row.get('rentals_count', 0),
        })

    return result


def get_day_rentals(day: date):
    rentals = (
        Rental.objects.filter(status='closed', end_at__date=day)
        .select_related('customer')
        .prefetch_related('rentalitem_set__item')
        .order_by('end_at')
    )
    return list(rentals)


def get_dashboard_data(days: int = 14):
    data = get_dashboard_metrics()
    data['daily_revenue'] = get_daily_revenue(days=days)
    data['selected_days'] = days
    return data
