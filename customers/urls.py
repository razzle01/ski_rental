from django.urls import path
from .views import customers_list, customer_create

urlpatterns = [
    path('', customers_list, name='customers_list'),
    path('new/', customer_create, name='customer_create'),
]