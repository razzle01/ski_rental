from django.contrib import messages
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.authz import (
    can_manage_staff_target,
    get_business_role,
    staff_management_required,
)

from .forms import StaffCreateForm, StaffEditForm, StaffPasswordResetForm
from .selectors import get_staff_queryset_for_actor
from .services import create_staff_user, reset_staff_password, toggle_staff_active, update_staff_user


ROLE_DISPLAY = {
    'employee': 'Сотрудник',
    'manager': 'Менеджер',
    'superuser': 'Суперпользователь',
}


def _get_staff_user_or_404(user_id):
    return get_object_or_404(User, pk=user_id)


def _enrich_users_for_template(actor, users):
    for user in users:
        role = get_business_role(user)
        user.business_role = role
        user.business_role_display = ROLE_DISPLAY.get(role, '—')
        user.can_manage_target = can_manage_staff_target(actor, user)
    return users


@staff_management_required
def staff_list(request):
    users = list(get_staff_queryset_for_actor(request.user))
    users = _enrich_users_for_template(request.user, users)
    return render(request, 'staff/list.html', {'staff_users': users})


@staff_management_required
def staff_create(request):
    if request.method == 'POST':
        form = StaffCreateForm(request.POST, actor=request.user)
        if form.is_valid():
            try:
                user = create_staff_user(
                    request.user,
                    username=form.cleaned_data['username'],
                    first_name=form.cleaned_data['first_name'],
                    last_name=form.cleaned_data['last_name'],
                    password=form.cleaned_data['password1'],
                    role=form.cleaned_data['role'],
                )
            except (PermissionDenied, ValidationError) as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, f'Аккаунт {user.username} создан.')
                return redirect('staff_list')
    else:
        form = StaffCreateForm(actor=request.user)

    return render(request, 'staff/create.html', {'form': form})


@staff_management_required
def staff_edit(request, user_id):
    target_user = _get_staff_user_or_404(user_id)
    if not can_manage_staff_target(request.user, target_user):
        raise PermissionDenied('У вас нет прав управлять этим аккаунтом.')

    if request.method == 'POST':
        form = StaffEditForm(request.POST, actor=request.user, target_user=target_user)
        if form.is_valid():
            try:
                update_staff_user(
                    request.user,
                    target_user_id=target_user.id,
                    username=form.cleaned_data['username'],
                    first_name=form.cleaned_data['first_name'],
                    last_name=form.cleaned_data['last_name'],
                    role=form.cleaned_data['role'],
                )
            except (PermissionDenied, ValidationError) as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, 'Данные сотрудника обновлены.')
                return redirect('staff_list')
    else:
        form = StaffEditForm(actor=request.user, target_user=target_user)

    return render(
        request,
        'staff/edit.html',
        {
            'form': form,
            'target_user': target_user,
        },
    )


@staff_management_required
def staff_password(request, user_id):
    target_user = _get_staff_user_or_404(user_id)
    if not can_manage_staff_target(request.user, target_user):
        raise PermissionDenied('У вас нет прав управлять этим аккаунтом.')

    if request.method == 'POST':
        form = StaffPasswordResetForm(request.POST, target_user=target_user)
        if form.is_valid():
            try:
                reset_staff_password(
                    request.user,
                    target_user_id=target_user.id,
                    new_password=form.cleaned_data['password1'],
                )
            except (PermissionDenied, ValidationError) as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, f'Пароль пользователя {target_user.username} обновлен.')
                return redirect('staff_list')
    else:
        form = StaffPasswordResetForm(target_user=target_user)

    return render(
        request,
        'staff/password.html',
        {
            'form': form,
            'target_user': target_user,
        },
    )


@require_POST
@staff_management_required
def staff_toggle_active(request, user_id):
    target_user = _get_staff_user_or_404(user_id)
    try:
        updated_user = toggle_staff_active(request.user, target_user_id=target_user.id)
    except (PermissionDenied, ValidationError) as exc:
        messages.error(request, str(exc))
    else:
        status = 'активирован' if updated_user.is_active else 'заблокирован'
        messages.success(request, f'Пользователь {updated_user.username} {status}.')
    return redirect('staff_list')
