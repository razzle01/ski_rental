from django.test import TestCase
from django.urls import reverse

from inventory.models import InventoryItem
from inventory.services import change_item_status


class InventoryStatusChangeTests(TestCase):
    def test_available_to_service(self):
        item = InventoryItem.objects.create(kind='skis', status='available')

        change_item_status(item.id, 'service')
        item.refresh_from_db()

        self.assertEqual(item.status, 'service')

    def test_service_to_available(self):
        item = InventoryItem.objects.create(kind='boots', status='service')

        change_item_status(item.id, 'available')
        item.refresh_from_db()

        self.assertEqual(item.status, 'available')

    def test_rented_cannot_be_changed_manually(self):
        item = InventoryItem.objects.create(kind='helmet', status='rented')

        response = self.client.post(reverse('inventory_to_service', args=[item.id]), follow=True)
        item.refresh_from_db()

        self.assertEqual(item.status, 'rented')
        messages = list(response.context['messages'])
        self.assertTrue(any('Нельзя изменить статус предмета, пока он находится в аренде.' in str(message) for message in messages))
