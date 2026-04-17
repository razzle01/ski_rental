from django.urls import path

from .views import analytics_dashboard, analytics_day_detail, analytics_export


urlpatterns = [
    path('', analytics_dashboard, name='analytics_dashboard'),
    path('day/<str:date_str>/', analytics_day_detail, name='analytics_day_detail'),
    path('export/', analytics_export, name='analytics_export'),
]
