from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from config.authz import ROLE_EMPLOYEE, ROLE_MANAGER


class StaffAccessTests(TestCase):
    def _create_user(self, username, password='testpass123', *, is_superuser=False):
        return User.objects.create_user(
            username=username,
            password=password,
            is_superuser=is_superuser,
            is_staff=is_superuser,
        )

    def _assign_role(self, user, role):
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)

    def setUp(self):
        Group.objects.get_or_create(name=ROLE_EMPLOYEE)
        Group.objects.get_or_create(name=ROLE_MANAGER)

        self.employee = self._create_user('employee_user')
        self._assign_role(self.employee, ROLE_EMPLOYEE)

        self.manager = self._create_user('manager_user')
        self._assign_role(self.manager, ROLE_MANAGER)

        self.second_manager = self._create_user('manager_user_2')
        self._assign_role(self.second_manager, ROLE_MANAGER)

        self.superuser = self._create_user('root_user', is_superuser=True)

    def test_employee_cannot_access_staff_pages(self):
        self.client.force_login(self.employee)

        response = self.client.get(reverse('staff_list'))
        self.assertEqual(response.status_code, 403)

    def test_manager_sees_only_employee_accounts(self):
        self.client.force_login(self.manager)

        response = self.client.get(reverse('staff_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.employee.username)
        self.assertNotContains(response, self.second_manager.username)
        self.assertNotContains(response, self.superuser.username)

    def test_superuser_sees_all_staff_accounts(self):
        self.client.force_login(self.superuser)

        response = self.client.get(reverse('staff_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.employee.username)
        self.assertContains(response, self.manager.username)
        self.assertContains(response, self.superuser.username)

    def test_manager_cannot_create_manager(self):
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse('staff_create'),
            data={
                'username': 'new_manager',
                'first_name': 'New',
                'last_name': 'Manager',
                'password1': 'StrongPass123',
                'password2': 'StrongPass123',
                'role': ROLE_MANAGER,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='new_manager').exists())

    def test_manager_can_create_employee(self):
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse('staff_create'),
            data={
                'username': 'new_employee',
                'first_name': 'New',
                'last_name': 'Employee',
                'password1': 'StrongPass123',
                'password2': 'StrongPass123',
                'role': ROLE_EMPLOYEE,
            },
        )

        self.assertRedirects(response, reverse('staff_list'))
        created = User.objects.get(username='new_employee')
        self.assertTrue(created.groups.filter(name=ROLE_EMPLOYEE).exists())
        self.assertFalse(created.groups.filter(name=ROLE_MANAGER).exists())

    def test_superuser_can_create_manager(self):
        self.client.force_login(self.superuser)

        response = self.client.post(
            reverse('staff_create'),
            data={
                'username': 'new_manager',
                'first_name': 'New',
                'last_name': 'Manager',
                'password1': 'StrongPass123',
                'password2': 'StrongPass123',
                'role': ROLE_MANAGER,
            },
        )

        self.assertRedirects(response, reverse('staff_list'))
        created = User.objects.get(username='new_manager')
        self.assertTrue(created.groups.filter(name=ROLE_MANAGER).exists())

    def test_manager_cannot_edit_manager(self):
        self.client.force_login(self.manager)

        response = self.client.get(reverse('staff_edit', args=[self.second_manager.id]))

        self.assertEqual(response.status_code, 403)

    def test_superuser_can_edit_manager(self):
        self.client.force_login(self.superuser)

        response = self.client.post(
            reverse('staff_edit', args=[self.manager.id]),
            data={
                'first_name': 'Updated',
                'last_name': 'Manager',
                'role': ROLE_MANAGER,
            },
        )

        self.assertRedirects(response, reverse('staff_list'))
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.first_name, 'Updated')

    def test_manager_can_reset_employee_password(self):
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse('staff_password', args=[self.employee.id]),
            data={
                'password1': 'NewStrongPass123',
                'password2': 'NewStrongPass123',
            },
        )

        self.assertRedirects(response, reverse('staff_list'))
        self.client.logout()
        self.assertTrue(self.client.login(username=self.employee.username, password='NewStrongPass123'))

    def test_manager_cannot_reset_manager_password(self):
        self.client.force_login(self.manager)

        response = self.client.post(
            reverse('staff_password', args=[self.second_manager.id]),
            data={
                'password1': 'NewStrongPass123',
                'password2': 'NewStrongPass123',
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_manager_can_toggle_employee_active(self):
        self.client.force_login(self.manager)
        self.assertTrue(self.employee.is_active)

        response = self.client.post(reverse('staff_toggle_active', args=[self.employee.id]))

        self.assertRedirects(response, reverse('staff_list'))
        self.employee.refresh_from_db()
        self.assertFalse(self.employee.is_active)

    def test_manager_cannot_toggle_manager_active(self):
        self.client.force_login(self.manager)

        response = self.client.post(reverse('staff_toggle_active', args=[self.second_manager.id]))

        self.assertRedirects(response, reverse('staff_list'))
        self.second_manager.refresh_from_db()
        self.assertTrue(self.second_manager.is_active)
