from django.urls import path

from .views import (
    staff_create,
    staff_edit,
    staff_list,
    staff_password,
    staff_toggle_active,
)

urlpatterns = [
    path('', staff_list, name='staff_list'),
    path('new/', staff_create, name='staff_create'),
    path('<int:user_id>/edit/', staff_edit, name='staff_edit'),
    path('<int:user_id>/password/', staff_password, name='staff_password'),
    path('<int:user_id>/toggle-active/', staff_toggle_active, name='staff_toggle_active'),
]
