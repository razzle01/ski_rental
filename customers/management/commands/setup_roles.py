from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand

from config.authz import ROLE_EMPLOYEE, ROLE_MANAGER


class Command(BaseCommand):
    help = 'Create default employee role groups (employee, manager).'

    def handle(self, *args, **options):
        created = []
        existing = []

        for group_name in (ROLE_EMPLOYEE, ROLE_MANAGER):
            _, is_created = Group.objects.get_or_create(name=group_name)
            if is_created:
                created.append(group_name)
            else:
                existing.append(group_name)

        if created:
            self.stdout.write(self.style.SUCCESS(f'Created groups: {", ".join(created)}'))
        if existing:
            self.stdout.write(f'Already existed: {", ".join(existing)}')
