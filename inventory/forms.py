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
    width = forms.CharField(
        label='Ширина',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    image = forms.ImageField(
        label='Изображение',
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control'}),
    )
    image_url = forms.CharField(
        label='Ссылка на изображение, если файл не загружен',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'https://... или /media/inventory/...'}),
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

    _WIDTH_KINDS = {'ski', 'snowboard'}

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get('kind')
        width = cleaned.get('width') or None
        if kind in self._WIDTH_KINDS:
            if not width:
                self.add_error('width', 'Введите ширину.')
            cleaned['width'] = width
        else:
            cleaned['width'] = None
        return cleaned

    class Meta:
        model = InventoryItem
        fields = ['kind', 'brand', 'model', 'size', 'width', 'image', 'image_url', 'price_day']


class InventoryCreateForm(InventoryBaseForm):

    def save(self, commit=True):
        item = super().save(commit=False)
        item.status = 'available'
        if commit:
            item.save()
        return item


class InventoryEditForm(InventoryBaseForm):
    pass
