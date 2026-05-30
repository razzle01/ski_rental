from django.contrib.auth.models import Group, User
from django.core.exceptions import PermissionDenied, ValidationError

from config.authz import (
    ROLE_EMPLOYEE,
    ROLE_MANAGER,
    can_manage_staff_target,
    get_assignable_roles,
)


def _get_target_user_or_raise(target_user_id):
    try:
        return User.objects.get(pk=target_user_id)
    except User.DoesNotExist as exc:
        raise ValidationError('Сотрудник не найден.') from exc


def _ensure_actor_can_assign_role(actor, role):
    assignable_roles = get_assignable_roles(actor)
    if role not in assignable_roles:
        raise PermissionDenied('У вас нет прав назначать выбранную роль.')


def _ensure_actor_can_manage_target(actor, target_user):
    if not can_manage_staff_target(actor, target_user):
        raise PermissionDenied('У вас нет прав управлять этим аккаунтом.')


def _set_business_role(user, role):
    if role not in {ROLE_EMPLOYEE, ROLE_MANAGER}:
        raise ValidationError('Недопустимая роль.')

    employee_group, _ = Group.objects.get_or_create(name=ROLE_EMPLOYEE)
    manager_group, _ = Group.objects.get_or_create(name=ROLE_MANAGER)

    user.groups.remove(employee_group, manager_group)
    target_group = employee_group if role == ROLE_EMPLOYEE else manager_group
    user.groups.add(target_group)


def create_staff_user(actor, *, username, first_name, last_name, password, role):
    _ensure_actor_can_assign_role(actor, role)

    if User.objects.filter(username=username).exists():
        raise ValidationError({'username': 'Пользователь с таким логином уже существует.'})

    user = User.objects.create_user(
        username=username,
        first_name=first_name,
        last_name=last_name,
        password=password,
        is_active=True,
        is_staff=False,
        is_superuser=False,
    )
    _set_business_role(user, role)
    return user


def update_staff_user(actor, *, target_user_id, username, first_name, last_name, role):
    target_user = _get_target_user_or_raise(target_user_id)
    _ensure_actor_can_manage_target(actor, target_user)
    _ensure_actor_can_assign_role(actor, role)

    if User.objects.filter(username=username).exclude(pk=target_user.pk).exists():
        raise ValidationError({'username': 'Пользователь с таким логином уже существует.'})

    target_user.username = username
    target_user.first_name = first_name
    target_user.last_name = last_name
    target_user.save(update_fields=['username', 'first_name', 'last_name'])
    _set_business_role(target_user, role)
    return target_user


def reset_staff_password(actor, *, target_user_id, new_password):
    target_user = _get_target_user_or_raise(target_user_id)
    _ensure_actor_can_manage_target(actor, target_user)

    target_user.set_password(new_password)
    target_user.save(update_fields=['password'])
    return target_user


def toggle_staff_active(actor, *, target_user_id):
    target_user = _get_target_user_or_raise(target_user_id)
    _ensure_actor_can_manage_target(actor, target_user)

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=['is_active'])
    return target_user
