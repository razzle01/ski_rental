from django import forms

from inventory.models import InventoryItem

from .models import Rental
from .services import validate_rental_start


class RentalForm(forms.ModelForm):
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
        error_messages={
            'invalid_choice': 'Один или несколько выбранных предметов уже недоступны. Обновите страницу.',
            'invalid_pk_value': 'Некорректный выбор инвентаря.',
        }
    )

    class Meta:
        model = Rental
        fields = ['customer', 'deposit_type', 'start_at']
        widgets = {
            'customer': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean_start_at(self):
        start_at = self.cleaned_data['start_at']
        validate_rental_start(start_at)
        return start_at
