from django import forms
from django.core.exceptions import ValidationError

from customers.constants import COUNTRY_PHONE_RULES
from inventory.models import InventoryItem

from .models import Rental
from .services import (
    normalize_local_phone,
    normalize_phone_code,
    resolve_inventory_item_by_code,
    validate_item_available_for_rental,
    validate_rental_start,
)


def _phone_code_options():
    grouped = {}
    for _, rules in COUNTRY_PHONE_RULES.items():
        code = rules['code']
        if code not in grouped:
            grouped[code] = {'labels': [], 'lengths': set()}
        grouped[code]['labels'].append(rules['label'])
        grouped[code]['lengths'].add(rules['local_digits'])

    choices = [('', '— выберите код страны —')]
    lengths = {}
    for code, data in grouped.items():
        labels = ' / '.join(dict.fromkeys(data['labels']))
        choices.append((code, f'{labels} ({code})'))
        lengths[code] = data['lengths']
    return choices, lengths


PHONE_CODE_CHOICES, PHONE_CODE_LENGTHS = _phone_code_options()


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
        widget=forms.Select(attrs={'class': 'form-select'}),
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
    deposit_type = forms.ChoiceField(
        choices=[('', '— выберите залог —'), *Rental.DEPOSIT_TYPE_CHOICES],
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

    def clean_start_at(self):
        start_at = self.cleaned_data['start_at']
        validate_rental_start(start_at)
        return start_at

    def clean_customer_name(self):
        value = (self.cleaned_data.get('customer_name') or '').strip()
        if not value:
            raise forms.ValidationError('Введите имя клиента.')
        return value

    def clean_customer_phone_code(self):
        value = normalize_phone_code(self.cleaned_data.get('customer_phone_code'))
        if not value:
            raise forms.ValidationError('Введите код страны.')
        return value

    def clean_customer_phone(self):
        value = normalize_local_phone(self.cleaned_data.get('customer_phone'))
        if not value:
            raise forms.ValidationError('Введите номер телефона.')
        return value

    def clean(self):
        cleaned_data = super().clean()
        phone_code = cleaned_data.get('customer_phone_code')
        phone = cleaned_data.get('customer_phone')

        if not phone_code or not phone:
            return cleaned_data

        required_lengths = PHONE_CODE_LENGTHS.get(phone_code, set())
        if required_lengths and len(phone) not in required_lengths:
            if len(required_lengths) == 1:
                only_length = next(iter(required_lengths))
                message = f'Для выбранного кода номер должен содержать {only_length} цифр.'
            else:
                lengths_label = ', '.join(str(value) for value in sorted(required_lengths))
                message = f'Для выбранного кода номер должен содержать одно из значений: {lengths_label} цифр.'
            self.add_error('customer_phone', message)

        selected_items = cleaned_data.get('items')
        selected_ids = set()
        if selected_items is not None:
            selected_ids.update(selected_items.values_list('id', flat=True))

        qr_scan_value = (cleaned_data.get('qr_scan_value') or '').strip()
        if qr_scan_value:
            codes = [code for code in qr_scan_value.split() if code]

            duplicates = []
            seen_codes = set()
            for code in codes:
                if code in seen_codes:
                    duplicates.append(code)
                seen_codes.add(code)
            if duplicates:
                unique_duplicates = []
                for code in duplicates:
                    if code not in unique_duplicates:
                        unique_duplicates.append(code)
                self.add_error(
                    'qr_scan_value',
                    f"Коды дублируются во вводе: {', '.join(unique_duplicates)}.",
                )
            else:
                for code in codes:
                    try:
                        qr_item = resolve_inventory_item_by_code(code)
                    except ValidationError as exc:
                        self.add_error('qr_scan_value', f'{code}: {exc.message}')
                        continue

                    try:
                        validate_item_available_for_rental(qr_item)
                    except ValidationError as exc:
                        self.add_error('qr_scan_value', f'{code}: {exc.message}')
                    if qr_item.id in selected_ids:
                        self.add_error('qr_scan_value', f'{code}: этот предмет уже выбран в списке инвентаря.')
                    else:
                        selected_ids.add(qr_item.id)

        if not selected_ids:
            self.add_error('items', 'Выберите хотя бы один предмет инвентаря.')
        elif 'items' not in self.errors:
            cleaned_data['items'] = InventoryItem.objects.filter(id__in=selected_ids)

        return cleaned_data


class RentalEditForm(forms.ModelForm):
    deposit_type = forms.ChoiceField(
        choices=[('', '— выберите залог —'), *Rental.DEPOSIT_TYPE_CHOICES],
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages={'required': 'Выберите залог.'},
    )

    start_at = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'form-control'})
    )

    class Meta:
        model = Rental
        fields = ['deposit_type', 'start_at']

    def clean_start_at(self):
        start_at = self.cleaned_data['start_at']
        validate_rental_start(start_at)
        return start_at


class RentalAddItemByQrForm(forms.Form):
    qr_scan_value = forms.CharField(
        required=True,
        label='QR-токен',
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'Сканируйте или вставьте QR-токен',
                'autocomplete': 'off',
            }
        ),
        error_messages={'required': 'Введите QR-токен предмета.'},
    )
