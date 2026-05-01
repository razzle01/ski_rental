from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404, redirect, render

from rentals.models import Rental

from config.filter_session import restore_filters
from .models import Customer
from .forms import CustomerForm
from .selectors import get_filtered_customers

_CUSTOMERS_FILTER_KEYS = ['q', 'created_from', 'created_to', 'status']


def customers_list(request):
    response = restore_filters(request, _CUSTOMERS_FILTER_KEYS, 'filters:customers_list')
    if response:
        return response

    customers = get_filtered_customers(request.GET)
    status_filter = (request.GET.get('status') or '').strip().lower()
    if status_filter not in {'active', 'inactive', 'all'}:
        status_filter = 'all'

    open_rentals = Rental.objects.filter(customer_id=OuterRef('pk'), status='open')
    if status_filter == 'active':
        customers = customers.annotate(has_open_rental=Exists(open_rentals)).filter(has_open_rental=True)
    elif status_filter == 'inactive':
        customers = customers.annotate(has_open_rental=Exists(open_rentals)).filter(has_open_rental=False)

    status_base_params = request.GET.copy()
    status_base_params.pop('status', None)

    all_params = status_base_params.copy()
    all_params['status'] = 'all'

    active_params = status_base_params.copy()
    active_params['status'] = 'active'

    inactive_params = status_base_params.copy()
    inactive_params['status'] = 'inactive'

    status_querystrings = {
        'all': all_params.urlencode(),
        'active': active_params.urlencode(),
        'inactive': inactive_params.urlencode(),
    }

    filters = {
        'q': request.GET.get('q', ''),
        'created_from': request.GET.get('created_from', ''),
        'created_to': request.GET.get('created_to', ''),
    }
    paginator = Paginator(customers, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    context = {
        'customers': page_obj,
        'page_obj': page_obj,
        'page_query_string': params.urlencode(),
        'filters': filters,
        'status_filter': status_filter,
        'status_querystrings': status_querystrings,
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


def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    if request.method == 'POST':
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            return redirect('customer_detail', pk=customer.pk)
    else:
        form = CustomerForm(instance=customer)

    return render(
        request,
        'customers/edit.html',
        {
            'form': form,
            'customer': customer,
        },
    )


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
