from django.urls import path

from .views import customer_create, customer_detail, customer_edit, customers_list

urlpatterns = [
    path('', customers_list, name='customers_list'),
    path('new/', customer_create, name='customer_create'),
    path('<int:pk>/edit/', customer_edit, name='customer_edit'),
    path('<int:pk>/', customer_detail, name='customer_detail'),
]
