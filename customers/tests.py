from django.test import TestCase

from customers.forms import CustomerForm
from customers.models import Customer


class CustomerFormTests(TestCase):
    def test_duplicate_phone_is_rejected(self):
        Customer.objects.create(
            name='Existing',
            country='ru',
            phone_code='+7',
            phone='9991234567',
        )

        form = CustomerForm(
            data={
                'name': 'New',
                'phone_code': '+7',
                'phone': '9991234567',
                'additional_info': '',
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn('phone', form.errors)

    def test_unique_phone_is_allowed(self):
        form = CustomerForm(
            data={
                'name': 'New',
                'phone_code': '+7',
                'phone': '9991234567',
                'additional_info': '',
            }
        )

        self.assertTrue(form.is_valid())
