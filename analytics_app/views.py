from datetime import date

from django.shortcuts import render, redirect
from django.http import Http404

from config.authz import manager_required

from .services import get_dashboard_data, get_day_rentals

ALLOWED_DAYS = {7, 14, 30, 90}
DEFAULT_DAYS = 14


@manager_required
def analytics_dashboard(request):
    try:
        days = int(request.GET.get('days', DEFAULT_DAYS))
    except (ValueError, TypeError):
        days = DEFAULT_DAYS
    if days not in ALLOWED_DAYS:
        days = DEFAULT_DAYS
    context = get_dashboard_data(days=days)
    context['allowed_days'] = sorted(ALLOWED_DAYS)
    return render(request, 'analytics_app/dashboard.html', context)


@manager_required
def analytics_day_detail(request, date_str):
    try:
        day = date.fromisoformat(date_str)
    except ValueError:
        raise Http404
    rentals = get_day_rentals(day)
    total = sum((r.total_price for r in rentals if r.total_price is not None), start=__import__('decimal').Decimal('0.00'))
    return render(request, 'analytics_app/day_detail.html', {
        'day': day,
        'rentals': rentals,
        'total': total,
    })
