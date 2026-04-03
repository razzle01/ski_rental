from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

ROLE_EMPLOYEE = 'employee'
ROLE_MANAGER = 'manager'


def _in_group(user, group_name):
    return user.groups.filter(name=group_name).exists()


def has_employee_access(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return _in_group(user, ROLE_EMPLOYEE) or _in_group(user, ROLE_MANAGER)


def is_manager(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return _in_group(user, ROLE_MANAGER)


def can_view_analytics(user):
    return is_manager(user)


def can_write_off_inventory(user):
    return is_manager(user)


def employee_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not has_employee_access(request.user):
            raise PermissionDenied('У вас нет доступа к внутренней системе.')
        return view_func(request, *args, **kwargs)

    return _wrapped


def manager_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_manager(request.user):
            raise PermissionDenied('У вас нет прав для выполнения этого действия.')
        return view_func(request, *args, **kwargs)

    return _wrapped
