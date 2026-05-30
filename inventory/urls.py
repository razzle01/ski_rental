from django.urls import path

from .views import (
    inventory_category_cover,
    inventory_category_create,
    inventory_category_edit,
    inventory_create,
    inventory_detail,
    inventory_edit,
    inventory_kind_list,
    inventory_list,
    inventory_scan_lookup,
    inventory_to_available,
    inventory_to_service,
    inventory_write_off,
)

urlpatterns = [
    path('', inventory_list, name='inventory_list'),
    path('kind/<str:kind>/', inventory_kind_list, name='inventory_kind_list'),
    path('cover/<str:kind>/', inventory_category_cover, name='inventory_category_cover'),
    path('category/<str:kind>/edit/', inventory_category_edit, name='inventory_category_edit'),
    path('category/new/', inventory_category_create, name='inventory_category_create'),
    path('new/', inventory_create, name='inventory_create'),
    path('scan/<uuid:token>/', inventory_scan_lookup, name='inventory_scan_lookup'),
    path('<int:pk>/edit/', inventory_edit, name='inventory_edit'),
    path('<int:pk>/', inventory_detail, name='inventory_detail'),
    path('<int:pk>/to-service/', inventory_to_service, name='inventory_to_service'),
    path('<int:pk>/to-available/', inventory_to_available, name='inventory_to_available'),
    path('<int:pk>/write-off/', inventory_write_off, name='inventory_write_off'),
]
