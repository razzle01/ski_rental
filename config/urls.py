from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('inventory/', include('inventory.urls')),
    path('customers/', include('customers.urls')),
    path('rentals/', include('rentals.urls')),
    path('analytics/', include('analytics_app.urls')),
]
