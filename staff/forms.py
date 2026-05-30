from django import forms
from django.contrib.auth.models import User
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError

from config.authz import ROLE_EMPLOYEE, ROLE_MANAGER, get_assignable_roles, get_business_role


ROLE_LABELS = {
    ROLE_EMPLOYEE: 'Сотрудник',
    ROLE_MANAGER: 'Менеджер',
}


class StaffCreateForm(forms.Form):
    username = forms.CharField(max_length=150, label='Логин', widget=forms.TextInput(attrs={'class': 'form-control'}))
    first_name = forms.CharField(max_length=150, required=False, label='Имя', widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=150, required=False, label='Фамилия', widget=forms.TextInput(attrs={'class': 'form-control'}))
    password1 = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}), label='Пароль')
    password2 = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}), label='Подтверждение пароля')
    role = forms.ChoiceField(label='Роль', widget=forms.Select(attrs={'class': 'form-select'}))

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fields['role'].choices = [(role, ROLE_LABELS[role]) for role in get_assignable_roles(actor)]

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('Пользователь с таким логином уже существует.')
        return username

    def clean_role(self):
        role = self.cleaned_data['role']
        if role not in get_assignable_roles(self.actor):
            raise forms.ValidationError('Вы не можете назначить эту роль.')
        return role

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Пароли не совпадают.')
            return cleaned_data

        if password1:
            try:
                password_validation.validate_password(password1)
            except DjangoValidationError as exc:
                self.add_error('password1', exc)
        return cleaned_data


class StaffEditForm(forms.Form):
    username = forms.CharField(max_length=150, label='Логин', widget=forms.TextInput(attrs={'class': 'form-control'}))
    first_name = forms.CharField(max_length=150, required=False, label='Имя', widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=150, required=False, label='Фамилия', widget=forms.TextInput(attrs={'class': 'form-control'}))
    role = forms.ChoiceField(label='Роль', widget=forms.Select(attrs={'class': 'form-select'}))

    def __init__(self, *args, actor, target_user, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.target_user = target_user
        self.fields['role'].choices = [(role, ROLE_LABELS[role]) for role in get_assignable_roles(actor)]

        if not self.is_bound:
            self.initial.update(
                {
                    'username': target_user.username,
                    'first_name': target_user.first_name,
                    'last_name': target_user.last_name,
                    'role': get_business_role(target_user),
                }
            )

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username=username).exclude(pk=self.target_user.pk).exists():
            raise forms.ValidationError('Пользователь с таким логином уже существует.')
        return username

    def clean_role(self):
        role = self.cleaned_data['role']
        if role not in get_assignable_roles(self.actor):
            raise forms.ValidationError('Вы не можете назначить эту роль.')
        return role


class StaffPasswordResetForm(forms.Form):
    password1 = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}), label='Новый пароль')
    password2 = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}), label='Подтверждение пароля')

    def __init__(self, *args, target_user, **kwargs):
        super().__init__(*args, **kwargs)
        self.target_user = target_user

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Пароли не совпадают.')
            return cleaned_data

        if password1:
            try:
                password_validation.validate_password(password1, user=self.target_user)
            except DjangoValidationError as exc:
                self.add_error('password1', exc)
        return cleaned_data
