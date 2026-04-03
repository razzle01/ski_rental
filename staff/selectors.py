from django.contrib.auth.models import Group, User
from django.db.models import Q

from config.authz import ROLE_EMPLOYEE, ROLE_MANAGER, can_manage_staff_section


def get_staff_queryset_for_actor(actor):
    if not can_manage_staff_section(actor):
        return User.objects.none()

    business_groups = Group.objects.filter(name__in=[ROLE_EMPLOYEE, ROLE_MANAGER])
    base_queryset = User.objects.filter(Q(is_superuser=True) | Q(groups__in=business_groups)).distinct()

    if actor.is_superuser:
        return base_queryset.order_by('username')

    return (
        base_queryset
        .filter(groups__name=ROLE_EMPLOYEE, is_superuser=False)
        .distinct()
        .order_by('username')
    )
