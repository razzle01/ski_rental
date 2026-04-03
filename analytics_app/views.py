from django.shortcuts import render

from config.authz import manager_required

from .services import get_dashboard_data



@manager_required
def analytics_dashboard(request):
    return render(request, 'analytics_app/dashboard.html', get_dashboard_data())
