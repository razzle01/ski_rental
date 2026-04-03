from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from config.authz import ROLE_EMPLOYEE, ROLE_MANAGER
from inventory.models import InventoryItem


class AuthAccessTests(TestCase):
    def _create_user(self, username, *, is_staff=False, is_superuser=False):
        return User.objects.create_user(
            username=username,
            password='testpass123',
            is_staff=is_staff,
            is_superuser=is_superuser,
        )

    def _assign_group(self, user, group_name):
        group, _ = Group.objects.get_or_create(name=group_name)
        user.groups.add(group)

    def test_unauthenticated_user_redirected_to_login(self):
        response = self.client.get(reverse('rental_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)

    def test_employee_cannot_open_analytics(self):
        user = self._create_user('employee_user')
        self._assign_group(user, ROLE_EMPLOYEE)
        self.client.force_login(user)

        response = self.client.get(reverse('analytics_dashboard'))
        self.assertEqual(response.status_code, 403)

    def test_manager_can_open_analytics(self):
        user = self._create_user('manager_user')
        self._assign_group(user, ROLE_MANAGER)
        self.client.force_login(user)

        response = self.client.get(reverse('analytics_dashboard'))
        self.assertEqual(response.status_code, 200)

    def test_employee_cannot_write_off_inventory(self):
        user = self._create_user('employee_write_off')
        self._assign_group(user, ROLE_EMPLOYEE)
        self.client.force_login(user)
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        response = self.client.post(reverse('inventory_write_off', args=[item.id]))
        item.refresh_from_db()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(item.status, 'available')

    def test_manager_can_write_off_inventory(self):
        user = self._create_user('manager_write_off')
        self._assign_group(user, ROLE_MANAGER)
        self.client.force_login(user)
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        response = self.client.post(reverse('inventory_write_off', args=[item.id]))
        item.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(item.status, 'written_off')

    def test_employee_ui_hides_manager_actions(self):
        user = self._create_user('employee_ui')
        self._assign_group(user, ROLE_EMPLOYEE)
        self.client.force_login(user)
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        list_response = self.client.get(reverse('inventory_list'))
        detail_response = self.client.get(reverse('inventory_detail', args=[item.id]))

        self.assertNotContains(list_response, '/analytics/')
        self.assertNotContains(detail_response, reverse('inventory_write_off', args=[item.id]))

    def test_non_superuser_staff_blocked_from_admin(self):
        staff_user = self._create_user('staff_user', is_staff=True)
        self.client.force_login(staff_user)

        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 403)

    def test_superuser_can_open_admin(self):
        superuser = self._create_user('root_user', is_staff=True, is_superuser=True)
        self.client.force_login(superuser)

        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 200)


class SetupRolesCommandTests(TestCase):
    def test_setup_roles_creates_default_groups(self):
        call_command('setup_roles')

        self.assertTrue(Group.objects.filter(name=ROLE_EMPLOYEE).exists())
        self.assertTrue(Group.objects.filter(name=ROLE_MANAGER).exists())
