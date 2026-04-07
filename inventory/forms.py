from decimal import Decimal

from django import forms

from .models import InventoryItem


class InventoryBaseForm(forms.ModelForm):
    kind = forms.ChoiceField(
        label='Тип',
        choices=[('', '— выберите тип —'), *InventoryItem.TYPE_CHOICES],
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages={'required': 'Выберите тип.'},
    )
    brand = forms.CharField(
        label='Бренд',
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
        error_messages={'required': 'Введите бренд.'},
    )
    sex = forms.ChoiceField(
        label='Пол',
        choices=InventoryItem.SEX_CHOICES,
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages={'required': 'Выберите пол.'},
    )
    model = forms.CharField(
        label='Модель',
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
        error_messages={'required': 'Введите модель.'},
    )
    size = forms.CharField(
        label='Размер',
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
        error_messages={'required': 'Введите размер.'},
    )
    image_url = forms.URLField(
        label='Ссылка на изображение',
        required=False,
        widget=forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://...'}),
        error_messages={'invalid': 'Введите корректную ссылку на изображение.'},
    )
    price_day = forms.DecimalField(
        label='Цена за сутки',
        required=True,
        min_value=Decimal('0'),
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
        error_messages={
            'required': 'Введите цену за сутки.',
            'invalid': 'Введите корректную цену за сутки.',
            'min_value': 'Цена за сутки не может быть отрицательной.',
        },
    )

    class Meta:
        model = InventoryItem
        fields = ['kind', 'sex', 'brand', 'model', 'size', 'image_url', 'price_day']


class InventoryCreateForm(InventoryBaseForm):

    def save(self, commit=True):
        item = super().save(commit=False)
        item.status = 'available'
        if commit:
            item.save()
        return item


class InventoryEditForm(InventoryBaseForm):
    pass
