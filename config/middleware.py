from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from .authz import has_employee_access


class InternalAccessMiddleware:
    INTERNAL_PREFIXES = ('/inventory/', '/customers/', '/rentals/', '/analytics/', '/staff/')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path

        if path.startswith(self.INTERNAL_PREFIXES):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), reverse('login'))
            if not has_employee_access(request.user):
                raise PermissionDenied('У вас нет доступа к внутренней системе.')

        if path.startswith('/admin/'):
            if request.user.is_authenticated and not request.user.is_superuser:
                raise PermissionDenied('Доступ к Django admin разрешён только суперпользователям.')

        return self.get_response(request)
