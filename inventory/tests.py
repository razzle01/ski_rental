import importlib
import uuid

from django.contrib.auth.models import Group, User
from django.apps import apps as django_apps
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from config.authz import ROLE_EMPLOYEE
from inventory.forms import InventoryCreateForm, InventoryEditForm
from inventory.models import InventoryItem
from inventory.selectors import get_filtered_inventory
from inventory.services import (
    change_item_status,
    get_inventory_qr_data_uri,
    get_inventory_qr_payload,
    write_off_item,
)

def login_employee(client, username='inventory_tester'):
    user = User.objects.create_user(username=username, password='testpass123')
    group, _ = Group.objects.get_or_create(name=ROLE_EMPLOYEE)
    user.groups.add(group)
    client.force_login(user)
    return user


class InventoryQrTokenTests(TestCase):
    def test_inventory_item_gets_inventory_code_automatically(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        self.assertIsNotNone(item.inventory_code)
        self.assertRegex(item.inventory_code, r'^\d{6}$')
        self.assertEqual(item.inventory_code, f'{item.pk:06d}')

    def test_inventory_codes_are_unique(self):
        first_item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )
        second_item = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='available',
            price_day=100,
        )

        self.assertNotEqual(first_item.inventory_code, second_item.inventory_code)

    def test_inventory_item_gets_qr_token_automatically(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        self.assertIsNotNone(item.qr_token)
        self.assertIsInstance(item.qr_token, uuid.UUID)

    def test_qr_tokens_are_unique(self):
        first_item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )
        second_item = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='available',
            price_day=100,
        )

        self.assertNotEqual(first_item.qr_token, second_item.qr_token)

    def test_qr_token_not_exposed_in_inventory_staff_forms(self):
        self.assertNotIn('qr_token', InventoryCreateForm().fields)
        self.assertNotIn('qr_token', InventoryEditForm().fields)
        self.assertNotIn('inventory_code', InventoryCreateForm().fields)
        self.assertNotIn('inventory_code', InventoryEditForm().fields)

    def test_qr_payload_uses_stable_token(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        payload = get_inventory_qr_payload(item)
        self.assertEqual(payload, str(item.qr_token))
        self.assertNotEqual(payload, str(item.id))

    def test_qr_data_uri_is_generated_for_item(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        qr_data_uri = get_inventory_qr_data_uri(item)

        self.assertIsNotNone(qr_data_uri)
        self.assertTrue(qr_data_uri.startswith('data:image/png;base64,'))

    def test_migration_backfill_populates_inventory_code_for_existing_rows(self):
        first_item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )
        second_item = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='available',
            price_day=100,
        )

        InventoryItem.objects.filter(id__in=[first_item.id, second_item.id]).update(inventory_code=None)

        migration_module = importlib.import_module('inventory.migrations.0007_inventoryitem_inventory_code')
        migration_module.populate_inventory_codes(django_apps, None)

        first_item.refresh_from_db()
        second_item.refresh_from_db()

        self.assertEqual(first_item.inventory_code, f'{first_item.pk:06d}')
        self.assertEqual(second_item.inventory_code, f'{second_item.pk:06d}')
        self.assertRegex(first_item.inventory_code, r'^\d{6}$')
        self.assertRegex(second_item.inventory_code, r'^\d{6}$')


class InventoryQrLookupTests(TestCase):
    def setUp(self):
        login_employee(self.client, username='inventory_qr_lookup')

    def test_scan_lookup_redirects_to_inventory_detail_for_valid_token(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        response = self.client.get(reverse('inventory_scan_lookup', kwargs={'token': item.qr_token}))

        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('inventory_detail', args=[item.id]), fetch_redirect_response=False)

    def test_scan_lookup_returns_404_for_unknown_token(self):
        missing_token = uuid.uuid4()

        response = self.client.get(reverse('inventory_scan_lookup', kwargs={'token': missing_token}))

        self.assertEqual(response.status_code, 404)

    def test_scan_lookup_returns_404_for_invalid_token_format(self):
        response = self.client.get('/inventory/scan/not-a-uuid/')

        self.assertEqual(response.status_code, 404)


class InventoryStatusChangeTests(TestCase):
    def setUp(self):
        login_employee(self.client, username='inventory_status_change')

    def test_available_to_service(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        change_item_status(item.id, 'service')
        item.refresh_from_db()

        self.assertEqual(item.status, 'service')

    def test_service_to_available(self):
        item = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='service',
            price_day=100,
        )

        change_item_status(item.id, 'available')
        item.refresh_from_db()

        self.assertEqual(item.status, 'available')

    def test_rented_cannot_be_changed_manually(self):
        item = InventoryItem.objects.create(
            kind='helmet',
            brand='Uvex',
            model='Race',
            size='M',
            status='rented',
            price_day=100,
        )

        response = self.client.post(reverse('inventory_to_service', args=[item.id]), follow=True)
        item.refresh_from_db()

        self.assertEqual(item.status, 'rented')
        messages = list(response.context['messages'])
        self.assertTrue(any('Нельзя изменить статус предмета, пока он находится в аренде.' in str(message) for message in messages))


class InventoryWriteOffTests(TestCase):
    def setUp(self):
        login_employee(self.client, username='inventory_write_off')

    def test_service_item_can_be_written_off(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='service',
            price_day=100,
        )

        write_off_item(item.id)
        item.refresh_from_db()

        self.assertEqual(item.status, 'written_off')

    def test_rented_item_cannot_be_written_off(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='rented',
            price_day=100,
        )

        with self.assertRaisesMessage(ValidationError, 'Нельзя списать предмет, пока он находится в аренде.'):
            write_off_item(item.id)

    def test_write_off_view_redirects_to_item_detail(self):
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
        self.assertRedirects(response, reverse('inventory_detail', args=[item.id]), fetch_redirect_response=False)
        self.assertEqual(item.status, 'written_off')

    def test_write_off_view_shows_error_for_rented_item(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='rented',
            price_day=100,
        )

        response = self.client.post(reverse('inventory_write_off', args=[item.id]), follow=True)
        item.refresh_from_db()

        self.assertEqual(item.status, 'rented')
        messages = list(response.context['messages'])
        self.assertTrue(any('Нельзя списать предмет, пока он находится в аренде.' in str(message) for message in messages))


class InventoryStatusFilterTests(TestCase):
    def setUp(self):
        self.available_item = InventoryItem.objects.create(
            kind='ski',
            brand='A',
            model='Avail',
            size='170',
            status='available',
            price_day=100,
        )
        self.written_off_item = InventoryItem.objects.create(
            kind='boots',
            brand='B',
            model='Off',
            size='42',
            status='written_off',
            price_day=100,
        )
        self.female_item = InventoryItem.objects.create(
            kind='ski',
            sex='female',
            brand='Head',
            model='Joy',
            size='160',
            status='available',
            price_day=100,
        )

    def test_status_filter_returns_written_off_items(self):
        items = get_filtered_inventory({'status': 'written_off'})
        self.assertNotIn(self.available_item, items)
        self.assertIn(self.written_off_item, items)

    def test_without_status_filter_returns_all_items(self):
        items = get_filtered_inventory({})
        self.assertIn(self.available_item, items)
        self.assertIn(self.written_off_item, items)

    def test_kind_filter_returns_only_selected_kind(self):
        items = get_filtered_inventory({'kind': 'ski'})
        self.assertIn(self.available_item, items)
        self.assertNotIn(self.written_off_item, items)

    def test_sex_filter_returns_only_selected_sex(self):
        items = get_filtered_inventory({'sex': 'female'})
        self.assertIn(self.female_item, items)
        self.assertNotIn(self.available_item, items)
        self.assertNotIn(self.written_off_item, items)

    def test_price_range_filters(self):
        items = get_filtered_inventory({'price_min': '90', 'price_max': '110'})
        self.assertIn(self.available_item, items)
        self.assertIn(self.written_off_item, items)
        self.assertIn(self.female_item, items)

        items = get_filtered_inventory({'price_min': '105'})
        self.assertNotIn(self.available_item, items)
        self.assertNotIn(self.written_off_item, items)


class InventoryTemplateBehaviorTests(TestCase):
    def setUp(self):
        login_employee(self.client, username='inventory_template_behavior')

    def test_inventory_list_has_no_service_status_actions(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        response = self.client.get(reverse('inventory_list'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, reverse('inventory_to_service', args=[item.id]))
        self.assertNotContains(response, reverse('inventory_to_available', args=[item.id]))

    def test_inventory_list_renders_unified_filter_block(self):
        InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        response = self.client.get(reverse('inventory_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Поиск')
        self.assertContains(response, 'Цена за сутки: от')
        self.assertContains(response, 'Цена за сутки: до')
        self.assertContains(response, 'name="kind"', html=False)
        self.assertContains(response, 'name="sex"', html=False)
        self.assertContains(response, 'name="status"', html=False)
        self.assertNotContains(response, 'name="brand"', html=False)
        self.assertNotContains(response, 'name="model"', html=False)
        self.assertNotContains(response, 'name="size"', html=False)
        self.assertNotContains(response, '⏷')

    def test_inventory_detail_write_off_has_confirmation(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        response = self.client.get(reverse('inventory_detail', args=[item.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'onsubmit="return confirm(')

    def test_inventory_detail_shows_qr_code_and_inventory_code(self):
        item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=100,
        )

        response = self.client.get(reverse('inventory_detail', args=[item.id]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'QR-код предмета')
        self.assertContains(response, item.inventory_code)
        self.assertNotContains(response, str(item.qr_token))
        self.assertContains(response, 'data:image/png;base64,')
        self.assertContains(response, 'Фото предмета')
        self.assertContains(response, item.image_url)
