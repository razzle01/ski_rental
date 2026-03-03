from django.shortcuts import render

from .services import get_dashboard_data



def analytics_dashboard(request):
    return render(request, 'analytics_app/dashboard.html', get_dashboard_data())
