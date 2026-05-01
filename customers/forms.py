import re

from django import forms

from .constants import COUNTRY_PHONE_RULES
from .models import Customer

_RIDER_LEVEL_CHOICES_WITH_EMPTY = [('', '— уровень —'), *Customer.RIDER_LEVEL_CHOICES]


def _phone_code_choices():
    choices = [('', 'код')]
    seen_codes = set()
    for country, rules in COUNTRY_PHONE_RULES.items():
        code = rules['code']
        if code in seen_codes:
            continue
        seen_codes.add(code)
        flag = rules.get('flag', '')
        label = f'{flag} {code}'.strip()
        choices.append((code, label))
    return choices


def _phone_code_to_country():
    mapping = {}
    for country, rules in COUNTRY_PHONE_RULES.items():
        mapping.setdefault(rules['code'], country)
    return mapping


PHONE_CODE_CHOICES = _phone_code_choices()
PHONE_CODE_TO_COUNTRY = _phone_code_to_country()


class CustomerForm(forms.ModelForm):
    phone_code = forms.ChoiceField(
        choices=PHONE_CODE_CHOICES,
        required=True,
        error_messages={'required': 'Выберите код страны.'},
        widget=forms.Select(attrs={'class': 'form-select phone-code-select'}),
    )

    height_cm = forms.IntegerField(
        label='Рост (см)',
        required=False,
        min_value=100,
        max_value=250,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '100', 'max': '250', 'placeholder': '170'}),
    )
    weight_kg = forms.IntegerField(
        label='Вес (кг)',
        required=False,
        min_value=20,
        max_value=250,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '20', 'max': '250', 'placeholder': '70'}),
    )
    rider_level = forms.ChoiceField(
        label='Уровень катания',
        required=False,
        choices=_RIDER_LEVEL_CHOICES_WITH_EMPTY,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    shoe_size = forms.IntegerField(
        label='Размер ноги (EU)',
        required=False,
        min_value=30,
        max_value=50,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '30', 'max': '50', 'placeholder': '42'}),
    )

    class Meta:
        model = Customer
        fields = ['name', 'phone', 'additional_info', 'height_cm', 'weight_kg', 'rider_level', 'shoe_size']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'additional_info': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.phone_code:
            self.fields['phone_code'].initial = self.instance.phone_code

    def clean_phone_code(self):
        phone_code = (self.cleaned_data.get('phone_code') or '').strip()
        if not phone_code:
            raise forms.ValidationError('Выберите код страны.')
        if phone_code not in PHONE_CODE_TO_COUNTRY:
            raise forms.ValidationError('Некорректный код страны.')
        return phone_code

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '')
        digits = re.sub(r'\D', '', phone)
        if not digits:
            raise forms.ValidationError('Введите номер телефона без кода страны.')

        phone_code = self.cleaned_data.get('phone_code') or (self.data.get('phone_code') or '').strip()
        if not phone_code:
            raise forms.ValidationError('Выберите код страны.')

        required_lengths = {
            rules['local_digits']
            for rules in COUNTRY_PHONE_RULES.values()
            if rules['code'] == phone_code
        }
        if required_lengths and len(digits) not in required_lengths:
            if len(required_lengths) == 1:
                expected = next(iter(required_lengths))
                raise forms.ValidationError(
                    f'Для выбранного кода номер должен содержать {expected} цифр.'
                )
            lengths = ', '.join(str(value) for value in sorted(required_lengths))
            raise forms.ValidationError(
                f'Для выбранного кода номер должен содержать одно из значений: {lengths} цифр.'
            )

        return digits

    def clean(self):
        cleaned_data = super().clean()
        phone_code = cleaned_data.get('phone_code')
        phone = cleaned_data.get('phone')
        if not phone_code or not phone:
            return cleaned_data

        duplicate_qs = Customer.objects.filter(phone_code=phone_code, phone=phone)
        if self.instance.pk:
            duplicate_qs = duplicate_qs.exclude(pk=self.instance.pk)

        if duplicate_qs.exists():
            self.add_error('phone', 'Клиент с таким номером уже существует.')

        return cleaned_data

    def clean_rider_level(self):
        return self.cleaned_data.get('rider_level') or ''

    def save(self, commit=True):
        customer = super().save(commit=False)
        selected_phone_code = self.cleaned_data['phone_code']
        customer.phone_code = selected_phone_code

        if (
            self.instance.pk
            and self.instance.country in COUNTRY_PHONE_RULES
            and COUNTRY_PHONE_RULES[self.instance.country]['code'] == selected_phone_code
        ):
            customer.country = self.instance.country
        else:
            customer.country = PHONE_CODE_TO_COUNTRY[selected_phone_code]

        customer.phone = self.cleaned_data['phone']

        if commit:
            customer.save()
        return customer
