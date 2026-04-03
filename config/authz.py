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


def can_manage_staff_section(user):
    return is_manager(user)


def get_business_role(user):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return 'superuser'
    if _in_group(user, ROLE_MANAGER):
        return ROLE_MANAGER
    if _in_group(user, ROLE_EMPLOYEE):
        return ROLE_EMPLOYEE
    return None


def get_assignable_roles(actor):
    if not actor.is_authenticated:
        return ()
    if actor.is_superuser:
        return (ROLE_EMPLOYEE, ROLE_MANAGER)
    if _in_group(actor, ROLE_MANAGER):
        return (ROLE_EMPLOYEE,)
    return ()


def can_manage_staff_target(actor, target):
    if not can_manage_staff_section(actor):
        return False

    if target.is_superuser:
        return False

    target_role = get_business_role(target)
    if actor.is_superuser:
        return target_role in {ROLE_EMPLOYEE, ROLE_MANAGER}

    return target_role == ROLE_EMPLOYEE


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


def staff_management_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not can_manage_staff_section(request.user):
            raise PermissionDenied('У вас нет доступа к разделу управления сотрудниками.')
        return view_func(request, *args, **kwargs)

    return _wrapped
