from django import forms

from .models import InventoryCategory, InventoryItem


def _all_kind_choices():
    custom = list(InventoryCategory.objects.values_list('code', 'label'))
    return [('', '— выберите тип —'), *InventoryItem.TYPE_CHOICES, *custom]


class InventoryBaseForm(forms.ModelForm):
    kind = forms.ChoiceField(
        label='Тип',
        choices=[],
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'}),
        error_messages={'required': 'Выберите тип.'},
    )
    brand = forms.CharField(
        label='Бренд',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    model = forms.CharField(
        label='Модель',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    size = forms.CharField(
        label='Размер',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    length = forms.IntegerField(
        label='Длина (см)',
        required=False,
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        error_messages={
            'invalid': 'Введите корректную длину.',
            'min_value': 'Длина не может быть отрицательной.',
        },
    )
    width = forms.CharField(
        label='Ширина (мм)',
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    image = forms.ImageField(
        label='Изображение',
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control'}),
    )
    price_day = forms.IntegerField(
        label='Цена за сутки (₽)',
        required=True,
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        error_messages={
            'required': 'Введите цену за сутки.',
            'invalid': 'Введите корректную цену за сутки.',
            'min_value': 'Цена за сутки не может быть отрицательной.',
        },
    )

    _WIDTH_KINDS = {'ski', 'snowboard'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['kind'].choices = _all_kind_choices()

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get('kind')

        if not kind:
            return cleaned

        builtin_kinds = {code for code, _ in InventoryItem.TYPE_CHOICES}

        if kind in builtin_kinds:
            if not cleaned.get('brand'):
                self.add_error('brand', 'Введите бренд.')
            if not cleaned.get('model'):
                self.add_error('model', 'Введите модель.')
            if not cleaned.get('size'):
                self.add_error('size', 'Введите размер.')
            cleaned['length'] = None
            width = cleaned.get('width') or None
            if kind in self._WIDTH_KINDS:
                if not width:
                    self.add_error('width', 'Введите ширину.')
                cleaned['width'] = width
            else:
                cleaned['width'] = None
        else:
            try:
                cat = InventoryCategory.objects.get(code=kind)
            except InventoryCategory.DoesNotExist:
                cat = None

            if cat:
                if cat.field_brand and not cleaned.get('brand'):
                    self.add_error('brand', 'Введите бренд.')
                if cat.field_model and not cleaned.get('model'):
                    self.add_error('model', 'Введите модель.')
                if cat.field_size and not cleaned.get('size'):
                    self.add_error('size', 'Введите размер.')
                length = cleaned.get('length')
                if cat.field_length:
                    if length is None:
                        self.add_error('length', 'Введите длину.')
                    cleaned['length'] = length
                else:
                    cleaned['length'] = None
                width = cleaned.get('width') or None
                if cat.field_width:
                    if not width:
                        self.add_error('width', 'Введите ширину.')
                    cleaned['width'] = width
                else:
                    cleaned['width'] = None
            else:
                cleaned['length'] = None
                cleaned['width'] = None

        return cleaned

    class Meta:
        model = InventoryItem
        fields = ['kind', 'brand', 'model', 'size', 'length', 'width', 'image', 'price_day']


class InventoryCreateForm(InventoryBaseForm):

    def save(self, commit=True):
        item = super().save(commit=False)
        item.status = 'available'
        if commit:
            item.save()
        return item


class InventoryEditForm(InventoryBaseForm):
    pass


class InventoryCategoryForm(forms.ModelForm):
    label = forms.CharField(
        label='Название категории',
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
        error_messages={'required': 'Введите название категории.'},
    )
    image = forms.ImageField(
        label='Изображение',
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control'}),
    )
    field_brand = forms.BooleanField(
        label='Бренд',
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    field_model = forms.BooleanField(
        label='Модель',
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    field_size = forms.BooleanField(
        label='Размер',
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    field_length = forms.BooleanField(
        label='Длина (в см)',
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    field_width = forms.BooleanField(
        label='Ширина',
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = InventoryCategory
        fields = ['label', 'image', 'field_brand', 'field_model', 'field_size', 'field_length', 'field_width']
