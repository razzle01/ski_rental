from django.urls import path
from .views import (
    rental_adjust_price,
    rental_cancel,
    rental_close,
    rental_close_debug,
    rental_create,
    rental_customer_lookup,
    rental_detail,
    rental_edit,
    rental_item_lookup,
    rental_item_remove,
    rental_item_service,
    rental_list,
    rental_recommendation,
)

urlpatterns = [
    path('', rental_list, name='rental_list'),
    path('new/', rental_create, name='rental_create'),
    path('customer-lookup/', rental_customer_lookup, name='rental_customer_lookup'),
    path('item-lookup/', rental_item_lookup, name='rental_item_lookup'),
    path('recommendation/', rental_recommendation, name='rental_recommendation'),
    path('<int:pk>/', rental_detail, name='rental_detail'),
    path('<int:pk>/edit/', rental_edit, name='rental_edit'),
    path('<int:pk>/adjust-price/', rental_adjust_price, name='rental_adjust_price'),
    path('<int:pk>/cancel/', rental_cancel, name='rental_cancel'),
    path('<int:pk>/close/', rental_close, name='rental_close'),
    path('<int:pk>/close-debug/', rental_close_debug, name='rental_close_debug'),
    path('<int:pk>/items/<int:item_id>/remove/', rental_item_remove, name='rental_item_remove'),
    path('<int:pk>/items/<int:item_id>/service/', rental_item_service, name='rental_item_service'),
]
