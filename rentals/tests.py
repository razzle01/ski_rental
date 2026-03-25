from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from customers.models import Customer
from inventory.models import InventoryItem
from rentals.forms import RentalForm
from rentals.models import Rental, RentalItem
from rentals.services import (
    add_item_to_open_rental_by_qr,
    cancel_rental,
    calculate_charge_breakdown,
    calculate_total_price,
    close_rental,
    mark_item_service,
    parse_inventory_qr_token,
    remove_item_from_open_rental,
    resolve_inventory_item_by_qr,
    update_open_rental,
    validate_working_time,
)
from django.core.exceptions import ValidationError


class RentalFormValidationTests(TestCase):
    def _aware(self, year, month, day, hour, minute=0):
        return timezone.make_aware(datetime(year, month, day, hour, minute), timezone.get_current_timezone())

    def setUp(self):
        self.item = InventoryItem.objects.create(
            kind='ski',
            brand='Rossignol',
            model='Hero',
            size='170',
            status='available',
            price_day=Decimal('1000.00'),
        )
        self.written_off_item = InventoryItem.objects.create(
            kind='boots',
            brand='Nordica',
            model='HF',
            size='42',
            status='written_off',
            price_day=Decimal('900.00'),
        )

    def _base_form_data(self):
        return {
            'customer_name': 'Иван',
            'customer_phone_code': '+7',
            'customer_phone': '9991234567',
            'customer_additional_info': '',
            'deposit_type': 'passport',
            'start_at': '2026-02-24T17:30',
            'items': [self.item.pk],
        }

    @patch('rentals.services.timezone.now')
    def test_start_at_within_one_minute_is_valid(self, mocked_now):
        mocked_now.return_value = self._aware(2026, 2, 24, 17, 30)

        form = RentalForm(
            data=self._base_form_data()
        )

        self.assertTrue(form.is_valid())

    def test_deposit_type_is_required(self):
        data = self._base_form_data()
        data['deposit_type'] = ''
        data['start_at'] = '2026-02-24T10:30'
        form = RentalForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn('Выберите залог.', form.errors['deposit_type'])

    @patch('rentals.services.timezone.now')
    def test_start_at_outside_working_hours_is_invalid(self, mocked_now):
        mocked_now.return_value = self._aware(2026, 2, 24, 22, 59)

        data = self._base_form_data()
        data['start_at'] = '2026-02-24T23:00'
        form = RentalForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn(
            'Операция недоступна: прокат работает с 08:00 до 23:00 (последняя операция — 22:59).',
            form.errors['start_at'],
        )

    @patch('rentals.services.timezone.now')
    def test_start_at_more_than_one_minute_from_now_is_allowed_for_manual_testing(self, mocked_now):
        mocked_now.return_value = self._aware(2026, 2, 24, 17, 30)

        data = self._base_form_data()
        data['start_at'] = '2026-02-24T17:32'
        form = RentalForm(data=data)

        self.assertTrue(form.is_valid())

    def test_written_off_item_is_not_available_in_rental_form(self):
        form = RentalForm()
        self.assertIn(self.item, form.fields['items'].queryset)
        self.assertNotIn(self.written_off_item, form.fields['items'].queryset)

    def test_customer_fields_are_required(self):
        data = self._base_form_data()
        data['customer_name'] = ''
        data['customer_phone_code'] = ''
        data['customer_phone'] = ''
        form = RentalForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn('customer_name', form.errors)
        self.assertIn('customer_phone_code', form.errors)
        self.assertIn('customer_phone', form.errors)

    def test_customer_phone_code_must_be_from_dropdown(self):
        data = self._base_form_data()
        data['customer_phone_code'] = '+999'
        form = RentalForm(data=data)

        self.assertFalse(form.is_valid())
        self.assertIn('customer_phone_code', form.errors)


class PricingServiceTests(TestCase):
    def _aware(self, year, month, day, hour, minute=0):
        return timezone.make_aware(datetime(year, month, day, hour, minute), timezone.get_current_timezone())

    def setUp(self):
        self.customer = Customer.objects.create(name='Test User', country='ru', phone_code='+7', phone='9991234567')
        self.item1 = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='rented',
            price_day=Decimal('1000.00'),
        )
        self.item2 = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='rented',
            price_day=Decimal('500.00'),
        )

    def test_validate_working_time_rejects_23_00(self):
        with self.assertRaisesMessage(
            ValidationError,
            'Операция недоступна: прокат работает с 08:00 до 23:00 (последняя операция — 22:59).',
        ):
            validate_working_time(self._aware(2026, 2, 24, 23, 0))

    def test_evening_same_day_return_counts_as_one_day(self):
        breakdown = calculate_charge_breakdown(
            self._aware(2026, 2, 24, 19, 0),
            self._aware(2026, 2, 24, 22, 0),
        )

        self.assertEqual(breakdown['charged_days'], 1)
        self.assertTrue(breakdown['same_day_evening_return'])
        self.assertTrue(breakdown['calculation_start'].startswith('2026-02-24T19:00:00'))

    def test_evening_next_day_moves_calculation_start_to_08_00(self):
        breakdown = calculate_charge_breakdown(
            self._aware(2026, 2, 24, 19, 0),
            self._aware(2026, 2, 25, 10, 0),
        )

        self.assertEqual(breakdown['charged_days'], 1)
        self.assertFalse(breakdown['same_day_evening_return'])
        self.assertTrue(breakdown['calculation_start'].startswith('2026-02-25T08:00:00'))

    def test_more_than_25_hours_adds_another_day(self):
        breakdown = calculate_charge_breakdown(
            self._aware(2026, 2, 24, 8, 0),
            self._aware(2026, 2, 25, 10, 1),
        )

        self.assertEqual(breakdown['charged_days'], 2)

    def test_calculate_total_price_uses_only_price_day_and_days(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 8, 0),
            end_at=self._aware(2026, 2, 25, 10, 1),
            status='open',
        )
        RentalItem.objects.create(rental=rental, item=self.item1)
        RentalItem.objects.create(rental=rental, item=self.item2)

        total = calculate_total_price(rental)

        self.assertEqual(total, Decimal('3000.00'))

    @patch('rentals.services.timezone.now')
    def test_close_rental_sets_total_breakdown_and_returns_items(self, mocked_now):
        mocked_now.return_value = self._aware(2026, 2, 24, 12, 0)

        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        RentalItem.objects.create(rental=rental, item=self.item1)
        RentalItem.objects.create(rental=rental, item=self.item2)

        close_rental(rental)

        rental.refresh_from_db()
        self.item1.refresh_from_db()
        self.item2.refresh_from_db()

        self.assertEqual(rental.status, 'closed')
        self.assertEqual(rental.end_at, mocked_now.return_value)
        self.assertEqual(rental.total_price, Decimal('1500.00'))
        self.assertEqual(rental.breakdown['charged_days'], 1)
        self.assertEqual(self.item1.status, 'available')
        self.assertEqual(self.item2.status, 'available')

    def test_close_rental_is_idempotent_when_already_closed_with_total(self):
        initial_end = self._aware(2026, 2, 25, 16, 0)
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            end_at=initial_end,
            status='closed',
            total_price=Decimal('123.45'),
            breakdown={'charged_days': 1, 'calculation_start': initial_end.isoformat(), 'same_day_evening_return': False},
        )

        close_rental(rental)
        rental.refresh_from_db()

        self.assertEqual(rental.total_price, Decimal('123.45'))
        self.assertEqual(rental.end_at, initial_end)
        self.assertEqual(rental.status, 'closed')

    def test_mark_item_service_sets_return_state_and_inventory_status(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        rental_item = RentalItem.objects.create(rental=rental, item=self.item1)

        mark_item_service(rental.id, self.item1.id)

        rental_item.refresh_from_db()
        self.item1.refresh_from_db()

        self.assertEqual(rental_item.return_state, 'service')
        self.assertEqual(self.item1.status, 'service')

    @patch('rentals.services.timezone.now')
    def test_close_rental_keeps_service_items_in_service(self, mocked_now):
        mocked_now.return_value = self._aware(2026, 2, 24, 12, 0)

        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        rental_item1 = RentalItem.objects.create(rental=rental, item=self.item1, return_state='service')
        rental_item2 = RentalItem.objects.create(rental=rental, item=self.item2)

        self.item1.status = 'service'
        self.item1.save(update_fields=['status'])

        close_rental(rental)

        rental_item1.refresh_from_db()
        rental_item2.refresh_from_db()
        self.item1.refresh_from_db()
        self.item2.refresh_from_db()

        self.assertEqual(rental_item1.return_state, 'service')
        self.assertEqual(self.item1.status, 'service')
        self.assertEqual(self.item2.status, 'available')

    def test_cancel_rental_sets_cancelled_and_releases_only_ok_items(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        RentalItem.objects.create(rental=rental, item=self.item1, return_state='service')
        RentalItem.objects.create(rental=rental, item=self.item2, return_state='ok')

        self.item1.status = 'service'
        self.item1.save(update_fields=['status'])

        cancel_rental(rental)

        rental.refresh_from_db()
        self.item1.refresh_from_db()
        self.item2.refresh_from_db()

        self.assertEqual(rental.status, 'cancelled')
        self.assertIsNone(rental.end_at)
        self.assertIsNone(rental.total_price)
        self.assertIsNone(rental.breakdown)
        self.assertEqual(self.item1.status, 'service')
        self.assertEqual(self.item2.status, 'available')

    def test_cancel_rental_rejects_closed_rental(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            end_at=self._aware(2026, 2, 24, 12, 0),
            status='closed',
            total_price=Decimal('1000.00'),
        )

        with self.assertRaisesMessage(ValidationError, 'Нельзя отменить закрытую аренду.'):
            cancel_rental(rental)

    def test_cancel_rental_rejects_already_cancelled_rental(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='cancelled',
        )

        with self.assertRaisesMessage(ValidationError, 'Аренда уже отменена.'):
            cancel_rental(rental)

    def test_update_open_rental_updates_allowed_fields(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )

        updated = update_open_rental(
            rental,
            deposit_type='driver_license',
            start_at=self._aware(2026, 2, 24, 11, 0),
        )

        updated.refresh_from_db()
        self.assertEqual(updated.deposit_type, 'driver_license')
        self.assertEqual(updated.start_at, self._aware(2026, 2, 24, 11, 0))

    def test_update_open_rental_rejects_non_open_status(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='closed',
        )

        with self.assertRaisesMessage(ValidationError, 'Редактировать можно только открытую аренду.'):
            update_open_rental(
                rental,
                deposit_type='other',
                start_at=self._aware(2026, 2, 24, 11, 0),
            )

    def test_remove_item_from_open_rental_removes_item_and_restores_inventory(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        item3 = InventoryItem.objects.create(
            kind='helmet',
            brand='Uvex',
            model='Ultra',
            size='L',
            status='rented',
            price_day=Decimal('300.00'),
        )
        RentalItem.objects.create(rental=rental, item=self.item1)
        RentalItem.objects.create(rental=rental, item=item3)

        remove_item_from_open_rental(rental.id, item3.id)

        self.assertFalse(RentalItem.objects.filter(rental=rental, item=item3).exists())
        item3.refresh_from_db()
        self.assertEqual(item3.status, 'available')

    def test_remove_item_from_open_rental_rejects_last_item(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        RentalItem.objects.create(rental=rental, item=self.item1)

        with self.assertRaisesMessage(
            ValidationError,
            'The last item cannot be removed from the rental. Use rental cancellation instead.',
        ):
            remove_item_from_open_rental(rental.id, self.item1.id)

    def test_parse_inventory_qr_token_supports_raw_prefixed_and_url_values(self):
        item = InventoryItem.objects.create(
            kind='helmet',
            brand='Smith',
            model='Level',
            size='M',
            status='available',
            price_day=Decimal('300.00'),
        )
        token = str(item.qr_token)

        self.assertEqual(parse_inventory_qr_token(token), item.qr_token)
        self.assertEqual(parse_inventory_qr_token(f'inventory:{token}'), item.qr_token)
        self.assertEqual(
            parse_inventory_qr_token(f'https://rental.local/inventory/scan/{token}/'),
            item.qr_token,
        )

    def test_resolve_inventory_item_by_qr_rejects_unknown_token(self):
        with self.assertRaisesMessage(ValidationError, 'Предмет по QR-коду не найден.'):
            resolve_inventory_item_by_qr(str(uuid4()))

    def test_add_item_to_open_rental_by_qr_adds_available_item(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        available_item = InventoryItem.objects.create(
            kind='helmet',
            brand='Smith',
            model='Level',
            size='L',
            status='available',
            price_day=Decimal('300.00'),
        )

        add_item_to_open_rental_by_qr(rental.id, str(available_item.qr_token))

        self.assertTrue(RentalItem.objects.filter(rental=rental, item=available_item).exists())
        available_item.refresh_from_db()
        self.assertEqual(available_item.status, 'rented')

    def test_add_item_to_open_rental_by_qr_rejects_duplicate_item(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        item = InventoryItem.objects.create(
            kind='helmet',
            brand='Smith',
            model='Level',
            size='L',
            status='rented',
            price_day=Decimal('300.00'),
        )
        RentalItem.objects.create(rental=rental, item=item)

        with self.assertRaisesMessage(ValidationError, 'Этот предмет уже добавлен в аренду.'):
            add_item_to_open_rental_by_qr(rental.id, str(item.qr_token))

    def test_add_item_to_open_rental_by_qr_rejects_non_open_rental(self):
        rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='closed',
        )
        available_item = InventoryItem.objects.create(
            kind='helmet',
            brand='Smith',
            model='Level',
            size='L',
            status='available',
            price_day=Decimal('300.00'),
        )

        with self.assertRaisesMessage(ValidationError, 'Редактировать можно только открытую аренду.'):
            add_item_to_open_rental_by_qr(rental.id, str(available_item.qr_token))


class RentalCloseViewTests(TestCase):
    def _aware(self, year, month, day, hour, minute=0):
        return timezone.make_aware(datetime(year, month, day, hour, minute), timezone.get_current_timezone())

    def setUp(self):
        self.customer = Customer.objects.create(name='Test User', country='ru', phone_code='+7', phone='9991234567')
        self.item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='rented',
            price_day=Decimal('1000.00'),
        )
        self.rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        RentalItem.objects.create(rental=self.rental, item=self.item)

    @patch('rentals.services.timezone.now')
    def test_close_view_redirects_to_detail_and_closes_rental(self, mocked_now):
        mocked_now.return_value = self._aware(2026, 2, 24, 12, 0)

        response = self.client.post(reverse('rental_close', args=[self.rental.pk]))

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, 'closed')
        self.assertIsNotNone(self.rental.total_price)

    @patch('rentals.services.timezone.now')
    def test_close_view_shows_error_outside_working_hours(self, mocked_now):
        mocked_now.return_value = self._aware(2026, 2, 24, 23, 0)

        response = self.client.post(reverse('rental_close', args=[self.rental.pk]), follow=True)

        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, 'open')
        messages = list(response.context['messages'])
        self.assertTrue(any('Операция недоступна' in str(message) for message in messages))

    def test_mark_item_service_view_redirects_to_detail(self):
        response = self.client.post(reverse('rental_item_service', args=[self.rental.pk, self.item.pk]))

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        rental_item = RentalItem.objects.get(rental=self.rental, item=self.item)
        self.assertEqual(rental_item.return_state, 'service')

    def test_cancel_view_redirects_to_list_and_cancels_rental(self):
        response = self.client.post(reverse('rental_cancel', args=[self.rental.pk]))

        self.assertRedirects(response, reverse('rental_list'))
        self.rental.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(self.rental.status, 'cancelled')
        self.assertEqual(self.item.status, 'available')

    def test_cancel_view_shows_error_for_closed_rental(self):
        self.rental.status = 'closed'
        self.rental.end_at = self._aware(2026, 2, 24, 12, 0)
        self.rental.total_price = Decimal('1000.00')
        self.rental.save(update_fields=['status', 'end_at', 'total_price'])

        response = self.client.post(reverse('rental_cancel', args=[self.rental.pk]), follow=True)

        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, 'closed')
        messages = list(response.context['messages'])
        self.assertTrue(any('Нельзя отменить закрытую аренду.' in str(message) for message in messages))

    def test_cancel_view_shows_error_for_already_cancelled_rental(self):
        self.rental.status = 'cancelled'
        self.rental.save(update_fields=['status'])

        response = self.client.post(reverse('rental_cancel', args=[self.rental.pk]), follow=True)

        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, 'cancelled')
        messages = list(response.context['messages'])
        self.assertTrue(any('Аренда уже отменена.' in str(message) for message in messages))

    @override_settings(DEBUG=True)
    def test_close_debug_view_closes_with_custom_end_time(self):
        response = self.client.post(
            reverse('rental_close_debug', args=[self.rental.pk]),
            data={'end_at': '2026-02-24T12:30'},
        )

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, 'closed')
        self.assertEqual(self.rental.end_at, self._aware(2026, 2, 24, 12, 30))

    @override_settings(DEBUG=True)
    def test_close_debug_view_shows_error_on_invalid_datetime(self):
        response = self.client.post(
            reverse('rental_close_debug', args=[self.rental.pk]),
            data={'end_at': 'bad-value'},
            follow=True,
        )

        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, 'open')
        messages = list(response.context['messages'])
        self.assertTrue(any('Некорректный формат времени.' in str(message) for message in messages))

    @override_settings(DEBUG=False)
    def test_close_debug_view_returns_404_when_debug_disabled(self):
        response = self.client.post(
            reverse('rental_close_debug', args=[self.rental.pk]),
            data={'end_at': '2026-02-24T12:30'},
        )

        self.assertEqual(response.status_code, 404)


class RentalEditViewTests(TestCase):
    def _aware(self, year, month, day, hour, minute=0):
        return timezone.make_aware(datetime(year, month, day, hour, minute), timezone.get_current_timezone())

    def setUp(self):
        self.customer = Customer.objects.create(name='Edit User', country='ru', phone_code='+7', phone='9991112233')
        self.item1 = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Cloud',
            size='165',
            status='rented',
            price_day=Decimal('1200.00'),
        )
        self.item2 = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='rented',
            price_day=Decimal('600.00'),
        )
        self.rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 10, 0),
            status='open',
        )
        RentalItem.objects.create(rental=self.rental, item=self.item1)
        RentalItem.objects.create(rental=self.rental, item=self.item2)

    def test_edit_page_is_available_for_open_rental(self):
        response = self.client.get(reverse('rental_edit', args=[self.rental.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Редактирование аренды')

    def test_edit_page_is_blocked_for_closed_rental(self):
        self.rental.status = 'closed'
        self.rental.save(update_fields=['status'])

        response = self.client.get(reverse('rental_edit', args=[self.rental.pk]), follow=True)

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        messages = list(response.context['messages'])
        self.assertTrue(any('Редактировать можно только открытую аренду.' in str(message) for message in messages))

    def test_edit_page_is_blocked_for_cancelled_rental(self):
        self.rental.status = 'cancelled'
        self.rental.save(update_fields=['status'])

        response = self.client.get(reverse('rental_edit', args=[self.rental.pk]), follow=True)

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        messages = list(response.context['messages'])
        self.assertTrue(any('Редактировать можно только открытую аренду.' in str(message) for message in messages))

    def test_edit_post_updates_only_allowed_fields(self):
        response = self.client.post(
            reverse('rental_edit', args=[self.rental.pk]),
            data={
                'deposit_type': 'driver_license',
                'start_at': '2026-02-24T11:30',
            },
            follow=True,
        )

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        self.rental.refresh_from_db()
        self.assertEqual(self.rental.deposit_type, 'driver_license')
        self.assertEqual(self.rental.start_at, self._aware(2026, 2, 24, 11, 30))

    def test_detail_shows_edit_button_only_for_open_rentals_and_list_hides_it(self):
        closed_rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 12, 0),
            status='closed',
        )

        list_response = self.client.get(reverse('rental_list'))
        self.assertNotContains(list_response, reverse('rental_edit', args=[self.rental.pk]))
        self.assertNotContains(list_response, reverse('rental_edit', args=[closed_rental.pk]))

        open_detail = self.client.get(reverse('rental_detail', args=[self.rental.pk]))
        closed_detail = self.client.get(reverse('rental_detail', args=[closed_rental.pk]))
        self.assertContains(open_detail, reverse('rental_edit', args=[self.rental.pk]))
        self.assertNotContains(closed_detail, reverse('rental_edit', args=[closed_rental.pk]))

    def test_remove_item_from_edit_view(self):
        response = self.client.post(reverse('rental_item_remove', args=[self.rental.pk, self.item2.pk]), follow=True)

        self.assertRedirects(response, reverse('rental_edit', args=[self.rental.pk]))
        self.assertFalse(RentalItem.objects.filter(rental=self.rental, item=self.item2).exists())
        self.item2.refresh_from_db()
        self.assertEqual(self.item2.status, 'available')

    def test_remove_last_item_is_blocked(self):
        RentalItem.objects.filter(rental=self.rental, item=self.item2).delete()

        response = self.client.post(reverse('rental_item_remove', args=[self.rental.pk, self.item1.pk]), follow=True)

        self.assertRedirects(response, reverse('rental_edit', args=[self.rental.pk]))
        self.assertTrue(RentalItem.objects.filter(rental=self.rental, item=self.item1).exists())
        messages = list(response.context['messages'])
        self.assertTrue(
            any(
                'The last item cannot be removed from the rental. Use rental cancellation instead.' in str(message)
                for message in messages
            )
        )

    def test_remove_item_is_blocked_for_non_open_rental(self):
        self.rental.status = 'closed'
        self.rental.save(update_fields=['status'])

        response = self.client.post(reverse('rental_item_remove', args=[self.rental.pk, self.item2.pk]), follow=True)

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        self.assertTrue(RentalItem.objects.filter(rental=self.rental, item=self.item2).exists())

    def test_add_item_by_qr_view_adds_available_item(self):
        item3 = InventoryItem.objects.create(
            kind='helmet',
            brand='Uvex',
            model='Race',
            size='M',
            status='available',
            price_day=Decimal('350.00'),
        )

        response = self.client.post(
            reverse('rental_item_add_by_qr', args=[self.rental.pk]),
            data={'qr_scan_value': str(item3.qr_token)},
            follow=True,
        )

        self.assertRedirects(response, reverse('rental_edit', args=[self.rental.pk]))
        self.assertTrue(RentalItem.objects.filter(rental=self.rental, item=item3).exists())
        item3.refresh_from_db()
        self.assertEqual(item3.status, 'rented')

    def test_add_item_by_qr_view_rejects_invalid_token(self):
        response = self.client.post(
            reverse('rental_item_add_by_qr', args=[self.rental.pk]),
            data={'qr_scan_value': 'bad-token'},
            follow=True,
        )

        self.assertRedirects(response, reverse('rental_edit', args=[self.rental.pk]))
        messages = list(response.context['messages'])
        self.assertTrue(any('Не удалось распознать QR-токен предмета.' in str(message) for message in messages))

    def test_add_item_by_qr_view_rejects_service_and_written_off_items(self):
        service_item = InventoryItem.objects.create(
            kind='helmet',
            brand='Service',
            model='X',
            size='L',
            status='service',
            price_day=Decimal('300.00'),
        )
        written_off_item = InventoryItem.objects.create(
            kind='poles',
            brand='Old',
            model='Y',
            size='120',
            status='written_off',
            price_day=Decimal('200.00'),
        )

        service_response = self.client.post(
            reverse('rental_item_add_by_qr', args=[self.rental.pk]),
            data={'qr_scan_value': str(service_item.qr_token)},
            follow=True,
        )
        written_off_response = self.client.post(
            reverse('rental_item_add_by_qr', args=[self.rental.pk]),
            data={'qr_scan_value': str(written_off_item.qr_token)},
            follow=True,
        )

        service_messages = list(service_response.context['messages'])
        written_off_messages = list(written_off_response.context['messages'])
        self.assertTrue(any('Предмет находится в сервисе' in str(message) for message in service_messages))
        self.assertTrue(any('Предмет списан' in str(message) for message in written_off_messages))

    def test_add_item_by_qr_view_rejects_duplicate_item(self):
        response = self.client.post(
            reverse('rental_item_add_by_qr', args=[self.rental.pk]),
            data={'qr_scan_value': f'inventory:{self.item1.qr_token}'},
            follow=True,
        )

        self.assertRedirects(response, reverse('rental_edit', args=[self.rental.pk]))
        messages = list(response.context['messages'])
        self.assertTrue(any('Этот предмет уже добавлен в аренду.' in str(message) for message in messages))

    def test_add_item_by_qr_view_is_blocked_for_non_open_rental(self):
        self.rental.status = 'closed'
        self.rental.save(update_fields=['status'])
        item3 = InventoryItem.objects.create(
            kind='helmet',
            brand='Uvex',
            model='Race',
            size='M',
            status='available',
            price_day=Decimal('350.00'),
        )

        response = self.client.post(
            reverse('rental_item_add_by_qr', args=[self.rental.pk]),
            data={'qr_scan_value': str(item3.qr_token)},
            follow=True,
        )

        self.assertRedirects(response, reverse('rental_detail', args=[self.rental.pk]))
        self.assertFalse(RentalItem.objects.filter(rental=self.rental, item=item3).exists())
        messages = list(response.context['messages'])
        self.assertTrue(any('Редактировать можно только открытую аренду.' in str(message) for message in messages))


class RentalCreateFlowTests(TestCase):
    def _aware(self, year, month, day, hour, minute=0):
        return timezone.make_aware(datetime(year, month, day, hour, minute), timezone.get_current_timezone())

    def setUp(self):
        self.item = InventoryItem.objects.create(
            kind='ski',
            brand='Atomic',
            model='Redster',
            size='170',
            status='available',
            price_day=Decimal('1000.00'),
        )

    def _rental_create_payload(self, **overrides):
        data = {
            'customer_name': 'Иван Петров',
            'customer_phone_code': '+7',
            'customer_phone': '9991234567',
            'customer_additional_info': 'Постоянный клиент',
            'deposit_type': 'passport',
            'start_at': '2026-02-24T10:30',
            'items': [self.item.pk],
        }
        data.update(overrides)
        return data

    def test_create_rental_creates_customer_when_not_found(self):
        response = self.client.post(reverse('rental_create'), data=self._rental_create_payload())

        self.assertRedirects(response, reverse('rental_list'))
        self.assertEqual(Customer.objects.count(), 1)
        rental = Rental.objects.get()
        customer = Customer.objects.get()
        self.assertEqual(rental.customer_id, customer.id)
        self.assertEqual(customer.phone_code, '+7')
        self.assertEqual(customer.phone, '9991234567')
        self.assertEqual(customer.country, 'ru')

    def test_create_rental_reuses_existing_customer_by_phone_code_and_phone(self):
        existing = Customer.objects.create(
            name='Старый клиент',
            country='ru',
            phone_code='+7',
            phone='9991234567',
            additional_info='existing',
        )

        response = self.client.post(
            reverse('rental_create'),
            data=self._rental_create_payload(customer_name='Другие данные', customer_additional_info='new info'),
        )

        self.assertRedirects(response, reverse('rental_list'))
        self.assertEqual(Customer.objects.count(), 1)
        rental = Rental.objects.get()
        self.assertEqual(rental.customer_id, existing.id)

    def test_create_rental_enriches_empty_fields_for_matched_customer(self):
        existing = Customer.objects.create(
            name='',
            country='ru',
            phone_code='+7',
            phone='9991234567',
            additional_info='',
        )

        response = self.client.post(
            reverse('rental_create'),
            data=self._rental_create_payload(
                customer_name='Иван Петров',
                customer_additional_info='Prefers longer skis',
            ),
        )

        self.assertRedirects(response, reverse('rental_list'))
        existing.refresh_from_db()
        self.assertEqual(existing.name, 'Иван Петров')
        self.assertEqual(existing.additional_info, 'Prefers longer skis')

    def test_create_rental_does_not_overwrite_non_empty_fields_for_matched_customer(self):
        existing = Customer.objects.create(
            name='Ivan Petrov',
            country='ru',
            phone_code='+7',
            phone='9991234567',
            additional_info='Regular customer',
        )

        response = self.client.post(
            reverse('rental_create'),
            data=self._rental_create_payload(
                customer_name='Ivan P.',
                customer_additional_info='Changed note',
            ),
        )

        self.assertRedirects(response, reverse('rental_list'))
        existing.refresh_from_db()
        self.assertEqual(existing.name, 'Ivan Petrov')
        self.assertEqual(existing.additional_info, 'Regular customer')

    def test_create_rental_derives_country_from_phone_code(self):
        response = self.client.post(
            reverse('rental_create'),
            data=self._rental_create_payload(customer_phone_code='+49', customer_phone='12345678901'),
        )

        self.assertRedirects(response, reverse('rental_list'))
        customer = Customer.objects.get()
        self.assertEqual(customer.phone_code, '+49')
        self.assertEqual(customer.country, 'de')

    def test_rental_customer_lookup_returns_customer_data(self):
        customer = Customer.objects.create(
            name='Lookup User',
            country='ru',
            phone_code='+7',
            phone='9991234567',
            additional_info='note',
        )

        response = self.client.get(
            reverse('rental_customer_lookup'),
            {'phone_code': '+7', 'phone': '(999) 123-45-67'},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['found'])
        self.assertEqual(payload['customer']['id'], customer.id)
        self.assertEqual(payload['customer']['name'], 'Lookup User')
        self.assertEqual(
            payload['customer']['customer_fields'],
            {'name': 'Lookup User', 'additional_info': 'note'},
        )

    def test_rental_customer_lookup_returns_not_found(self):
        response = self.client.get(
            reverse('rental_customer_lookup'),
            {'phone_code': '+7', 'phone': '9990000000'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'found': False})

    def test_rental_item_lookup_resolves_valid_qr_payload(self):
        response = self.client.get(
            reverse('rental_item_lookup'),
            {'value': f'inventory:{self.item.qr_token}'},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['item']['id'], self.item.id)
        self.assertEqual(payload['item']['inventory_code'], self.item.inventory_code)

    def test_rental_item_lookup_rejects_invalid_payload(self):
        response = self.client.get(
            reverse('rental_item_lookup'),
            {'value': 'bad-value'},
        )

        self.assertEqual(response.status_code, 400)
        payload = response.json()
        self.assertFalse(payload['ok'])

    def test_rental_item_lookup_rejects_unavailable_item(self):
        self.item.status = 'service'
        self.item.save(update_fields=['status'])

        response = self.client.get(
            reverse('rental_item_lookup'),
            {'value': str(self.item.qr_token)},
        )

        self.assertEqual(response.status_code, 400)
        payload = response.json()
        self.assertFalse(payload['ok'])
        self.assertIn('недоступен', payload['error'].lower())

    def test_create_rental_accepts_inventory_code_without_manual_item_selection(self):
        payload = self._rental_create_payload(items=[], qr_scan_value=self.item.inventory_code)

        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertRedirects(response, reverse('rental_list'))
        rental = Rental.objects.get()
        self.assertTrue(RentalItem.objects.filter(rental=rental, item=self.item).exists())
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'rented')

    def test_create_rental_accepts_multiple_inventory_codes_separated_by_spaces(self):
        second_item = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='available',
            price_day=Decimal('600.00'),
        )

        payload = self._rental_create_payload(
            items=[],
            qr_scan_value=f'{self.item.inventory_code} {second_item.inventory_code}',
        )
        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertRedirects(response, reverse('rental_list'))
        rental = Rental.objects.get()
        self.assertTrue(RentalItem.objects.filter(rental=rental, item=self.item).exists())
        self.assertTrue(RentalItem.objects.filter(rental=rental, item=second_item).exists())
        self.item.refresh_from_db()
        second_item.refresh_from_db()
        self.assertEqual(self.item.status, 'rented')
        self.assertEqual(second_item.status, 'rented')

    def test_create_rental_accepts_multiple_inventory_codes_with_extra_spaces(self):
        second_item = InventoryItem.objects.create(
            kind='boots',
            brand='Head',
            model='Edge',
            size='42',
            status='available',
            price_day=Decimal('600.00'),
        )

        payload = self._rental_create_payload(
            items=[],
            qr_scan_value=f'  {self.item.inventory_code}   {second_item.inventory_code}   ',
        )
        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertRedirects(response, reverse('rental_list'))
        rental = Rental.objects.get()
        self.assertEqual(RentalItem.objects.filter(rental=rental).count(), 2)

    def test_create_rental_rejects_invalid_inventory_code(self):
        payload = self._rental_create_payload(items=[], qr_scan_value='bad-token')

        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Код инвентаря должен содержать ровно 6 цифр.')

    def test_create_rental_rejects_unknown_inventory_code(self):
        payload = self._rental_create_payload(items=[], qr_scan_value='999999')

        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Предмет с таким кодом инвентаря не найден.')

    def test_create_rental_rejects_unavailable_item_from_inventory_code(self):
        self.item.status = 'service'
        self.item.save(update_fields=['status'])
        payload = self._rental_create_payload(items=[], qr_scan_value=self.item.inventory_code)

        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'{self.item.inventory_code}: Предмет находится в сервисе и недоступен для аренды.')

    def test_create_rental_rejects_duplicate_item_selected_and_scanned(self):
        payload = self._rental_create_payload(items=[self.item.pk], qr_scan_value=self.item.inventory_code)

        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'{self.item.inventory_code}: этот предмет уже выбран в списке инвентаря.')

    def test_create_rental_rejects_duplicate_codes_in_input(self):
        payload = self._rental_create_payload(
            items=[],
            qr_scan_value=f'{self.item.inventory_code} {self.item.inventory_code}',
        )

        response = self.client.post(reverse('rental_create'), data=payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Коды дублируются во вводе:')


class RentalListFilterTests(TestCase):
    def _aware(self, year, month, day, hour, minute=0):
        return timezone.make_aware(datetime(year, month, day, hour, minute), timezone.get_current_timezone())

    def setUp(self):
        self.customer = Customer.objects.create(name='List User', country='ru', phone_code='+7', phone='9991234567')
        self.open_rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 24, 9, 0),
            status='open',
        )
        self.closed_rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 23, 9, 0),
            end_at=self._aware(2026, 2, 23, 12, 0),
            status='closed',
            total_price=Decimal('1000.00'),
        )
        self.cancelled_rental = Rental.objects.create(
            customer=self.customer,
            deposit_type='passport',
            start_at=self._aware(2026, 2, 22, 9, 0),
            status='cancelled',
        )

    def test_status_filter_cancelled_returns_only_cancelled(self):
        response = self.client.get(reverse('rental_list'), {'status': 'cancelled'})

        rentals = list(response.context['rentals'])
        self.assertEqual(rentals, [self.cancelled_rental])
