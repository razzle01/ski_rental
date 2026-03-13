import re

from django import forms

from .constants import COUNTRY_PHONE_RULES
from .models import Customer


class CustomerForm(forms.ModelForm):
    country = forms.ChoiceField(
        choices=[('', '— выберите страну —'), *Customer._meta.get_field('country').choices],
        required=True,
        error_messages={'required': 'Выберите страну.'},
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = Customer
        fields = ['name', 'country', 'phone', 'additional_info']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'additional_info': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def clean_country(self):
        country = self.cleaned_data.get('country')
        if not country:
            raise forms.ValidationError('Выберите страну.')
        return country

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '')
        digits = re.sub(r'\D', '', phone)
        if not digits:
            raise forms.ValidationError('Введите номер телефона без кода страны.')

        country = self.cleaned_data.get('country')
        if not country:
            raise forms.ValidationError('Выберите страну.')

        rules = COUNTRY_PHONE_RULES[country]
        required_len = rules['local_digits']
        if len(digits) != required_len:
            raise forms.ValidationError(
                f'Для выбранной страны номер должен содержать {required_len} цифр.'
            )

        return digits

    def clean(self):
        cleaned_data = super().clean()
        country = cleaned_data.get('country')
        phone = cleaned_data.get('phone')
        if not country or not phone:
            return cleaned_data

        phone_code = COUNTRY_PHONE_RULES[country]['code']
        duplicate_qs = Customer.objects.filter(phone_code=phone_code, phone=phone)
        if self.instance.pk:
            duplicate_qs = duplicate_qs.exclude(pk=self.instance.pk)

        if duplicate_qs.exists():
            self.add_error('phone', 'Клиент с таким номером уже существует.')

        return cleaned_data

    def save(self, commit=True):
        customer = super().save(commit=False)
        rules = COUNTRY_PHONE_RULES[customer.country]
        customer.phone_code = rules['code']
        customer.phone = self.cleaned_data['phone']

        if commit:
            customer.save()
        return customer
