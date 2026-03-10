from django.shortcuts import get_object_or_404, redirect, render

from rentals.models import Rental

from .models import Customer
from .forms import CustomerForm
from .selectors import get_filtered_customers

def customers_list(request):
    customers = get_filtered_customers(request.GET)
    filters = {
        'q': request.GET.get('q', ''),
        'country': request.GET.get('country', ''),
        'created_from': request.GET.get('created_from', ''),
        'created_to': request.GET.get('created_to', ''),
    }
    context = {
        'customers': customers,
        'filters': filters,
        'country_choices': Customer._meta.get_field('country').choices,
    }
    return render(request, 'customers/list.html', context)

def customer_create(request):
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('customers_list')
    else:
        form = CustomerForm()
    return render(request, 'customers/create.html', {'form': form})


def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    rentals = Rental.objects.filter(customer=customer).order_by('-created_at')
    return render(
        request,
        'customers/detail.html',
        {
            'customer': customer,
            'rentals': rentals,
        },
    )
