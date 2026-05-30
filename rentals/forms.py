from django import forms

from customers.constants import COUNTRY_PHONE_RULES
from customers.models import Customer
from inventory.models import InventoryItem

from .models import Rental
from .services import (
    normalize_local_phone,
    normalize_phone_code,
    validate_rental_start,
)

_RIDER_LEVEL_CHOICES = [
    ('beginner', 'Новичок'),
    ('intermediate', 'Средний'),
    ('advanced', 'Продвинутый'),
]

_RIDING_STYLE_CHOICES = [
    ('piste', 'Трассовый'),
    ('universal', 'Универсальный'),
    ('freeride', 'Фрирайд'),
]

_ALLOWED_RIDING_STYLES_BY_LEVEL = {
    'beginner': {'piste'},
    'intermediate': {'piste', 'universal'},
    'advanced': {'piste', 'universal', 'freeride'},
}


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


class RentalForm(forms.ModelForm):
    customer_name = forms.CharField(
        max_length=255,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'data-customer-field': 'name'}),
        error_messages={'required': 'Введите имя клиента.'},
    )
    customer_phone_code = forms.ChoiceField(
        required=True,
        choices=PHONE_CODE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select phone-code-select'}),
        error_messages={'required': 'Введите код страны.'},
    )
    customer_phone = forms.CharField(
        required=True,
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
        error_messages={'required': 'Введите номер телефона.'},
    )
    customer_additional_info = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'data-customer-field': 'additional_info'}),
    )
    customer_height_cm = forms.IntegerField(
        required=False,
        min_value=90,
        max_value=250,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '90', 'max': '250',
            'data-rider-field': 'height_cm',
        }),
    )
    customer_weight_kg = forms.IntegerField(
        required=False,
        min_value=15,
        max_value=250,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '15', 'max': '250',
            'data-rider-field': 'weight_kg',
        }),
    )
    customer_rider_level = forms.ChoiceField(
        required=False,
        choices=_RIDER_LEVEL_CHOICES,
        initial='beginner',
        widget=forms.Select(attrs={'class': 'form-select', 'data-rider-field': 'rider_level'}),
    )
    customer_riding_style = forms.ChoiceField(
        required=False,
        choices=_RIDING_STYLE_CHOICES,
        initial='piste',
        widget=forms.Select(attrs={'class': 'form-select', 'data-rider-field': 'riding_style'}),
    )
    customer_shoe_size = forms.IntegerField(
        required=False,
        min_value=16,
        max_value=50,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '16', 'max': '50',
            'data-rider-field': 'shoe_size',
        }),
    )
    deposit_type = forms.ChoiceField(
        choices=Rental.DEPOSIT_TYPE_CHOICES,
        initial='passport',
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages={'required': 'Выберите залог.'},
    )

    start_at = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'})
    )

    items = forms.ModelMultipleChoiceField(
        queryset=InventoryItem.objects.filter(status='available'),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        error_messages={
            'invalid_choice': 'Один или несколько выбранных предметов уже недоступны. Обновите страницу.',
            'invalid_pk_value': 'Некорректный выбор инвентаря.',
        }
    )
    qr_scan_value = forms.CharField(
        required=False,
        label='Код инвентаря',
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Например: 000123',
                'autocomplete': 'off',
            }
        ),
    )

    class Meta:
        model = Rental
        fields = ['deposit_type', 'start_at']

    def __init__(self, *args, locked_customer=None, **kwargs):
        self.locked_customer = locked_customer
        super().__init__(*args, **kwargs)

        if not self.locked_customer:
            return

        self.fields['customer_name'].initial = self.locked_customer.name
        self.fields['customer_phone_code'].initial = self.locked_customer.phone_code
        self.fields['customer_phone'].initial = self.locked_customer.phone
        self.fields['customer_additional_info'].initial = self.locked_customer.additional_info
        self.fields['customer_height_cm'].initial = self.locked_customer.height_cm
        self.fields['customer_shoe_size'].initial = self.locked_customer.shoe_size

        for field_name in (
            'customer_name',
            'customer_phone_code',
            'customer_phone',
            'customer_additional_info',
        ):
            field = self.fields[field_name]
            field.disabled = True
            field.required = False

    def clean_start_at(self):
        start_at = self.cleaned_data['start_at']
        validate_rental_start(start_at)
        return start_at

    def clean_customer_name(self):
        if self.locked_customer is not None:
            return self.locked_customer.name
        value = (self.cleaned_data.get('customer_name') or '').strip()
        if not value:
            raise forms.ValidationError('Введите имя клиента.')
        return value

    def clean_customer_phone_code(self):
        if self.locked_customer is not None:
            return self.locked_customer.phone_code
        value = normalize_phone_code(self.cleaned_data.get('customer_phone_code'))
        if not value:
            raise forms.ValidationError('Введите код страны.')
        return value

    def clean_customer_phone(self):
        if self.locked_customer is not None:
            return self.locked_customer.phone
        value = normalize_local_phone(self.cleaned_data.get('customer_phone'))
        if not value:
            raise forms.ValidationError('Введите номер телефона.')

        phone_code = self.cleaned_data.get('customer_phone_code') or (self.data.get('customer_phone_code') or '').strip()
        if not phone_code:
            raise forms.ValidationError('Выберите код страны.')

        required_lengths = {
            rules['local_digits']
            for rules in COUNTRY_PHONE_RULES.values()
            if rules['code'] == phone_code
        }
        if required_lengths and len(value) not in required_lengths:
            if len(required_lengths) == 1:
                expected = next(iter(required_lengths))
                raise forms.ValidationError(
                    f'Для выбранного кода номер должен содержать {expected} цифр.'
                )
            lengths = ', '.join(str(length) for length in sorted(required_lengths))
            raise forms.ValidationError(
                f'Для выбранного кода номер должен содержать одно из значений: {lengths} цифр.'
            )

        return value

    def clean(self):
        cleaned_data = super().clean()
        selected_items = cleaned_data.get('items')
        if not selected_items:
            self.add_error('items', 'Выберите хотя бы один предмет инвентаря.')

        rider_level = cleaned_data.get('customer_rider_level')
        riding_style = cleaned_data.get('customer_riding_style')
        if rider_level and riding_style:
            allowed_styles = _ALLOWED_RIDING_STYLES_BY_LEVEL.get(rider_level, set())
            if riding_style not in allowed_styles:
                self.add_error('customer_riding_style', 'Этот стиль недоступен для выбранного уровня катания.')

        return cleaned_data


class RentalEditForm(forms.ModelForm):
    deposit_type = forms.ChoiceField(
        choices=[('', '— выберите залог —'), *Rental.DEPOSIT_TYPE_CHOICES],
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages={'required': 'Выберите залог.'},
    )

    start_at = forms.DateTimeField(
        input_formats=['%Y-%m-%dT%H:%M', '%Y-%m-%dT%H:%M:%S'],
        widget=forms.DateTimeInput(
            attrs={'type': 'datetime-local', 'class': 'form-control'},
            format='%Y-%m-%dT%H:%M',
        ),
    )

    class Meta:
        model = Rental
        fields = ['deposit_type', 'start_at']

    def clean_start_at(self):
        start_at = self.cleaned_data['start_at']
        validate_rental_start(start_at)
        return start_at
