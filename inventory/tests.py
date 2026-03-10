from django.test import TestCase
from django.urls import reverse

from inventory.models import InventoryItem
from inventory.services import change_item_status


class InventoryStatusChangeTests(TestCase):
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
