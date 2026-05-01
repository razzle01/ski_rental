from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect
from django.urls import path, include


def _admin_superuser_only(request):
    return request.user.is_active and request.user.is_superuser


admin.site.has_permission = _admin_superuser_only


urlpatterns = [
    path('', lambda request: redirect('rental_list')),
    path(
        'login/',
        auth_views.LoginView.as_view(template_name='registration/login.html'),
        name='login',
    ),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('admin/', admin.site.urls),
    path('inventory/', include('inventory.urls')),
    path('customers/', include('customers.urls')),
    path('rentals/', include('rentals.urls')),
    path('analytics/', include('analytics_app.urls')),
    path('staff/', include('staff.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
