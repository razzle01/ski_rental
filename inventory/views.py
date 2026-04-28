from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.authz import manager_required
from config.filter_session import restore_filters
from rentals.models import RentalItem

from .forms import InventoryCreateForm, InventoryEditForm
from .models import InventoryItem
from .selectors import get_filtered_inventory
from .services import change_item_status, get_inventory_qr_data_uri, write_off_item

_INVENTORY_FILTER_KEYS = ['q', 'kind', 'sex', 'price_min', 'price_max', 'status']


def inventory_list(request):
    response = restore_filters(request, _INVENTORY_FILTER_KEYS, 'filters:inventory_list')
    if response:
        return response

    filters = {
        'q': request.GET.get('q', ''),
        'kind': request.GET.get('kind', ''),
        'sex': request.GET.get('sex', ''),
        'price_min': request.GET.get('price_min', ''),
        'price_max': request.GET.get('price_max', ''),
        'status': request.GET.get('status', ''),
    }
    filter_options = {
        'kind': InventoryItem.TYPE_CHOICES,
        'sex': InventoryItem.SEX_CHOICES,
        'status': [
            ('available', 'Доступно'),
            ('rented', 'В аренде'),
            ('service', 'Сервис'),
            ('written_off', 'Списан'),
        ],
    }
    qs = get_filtered_inventory(request.GET)
    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(
        request,
        'inventory/list.html',
        {
            'items': page_obj,
            'page_obj': page_obj,
            'page_query_string': params.urlencode(),
            'filters': filters,
            'filter_options': filter_options,
        },
    )


def inventory_create(request):
    if request.method == 'POST':
        form = InventoryCreateForm(request.POST)
        if form.is_valid():
            item = form.save()
            return redirect('inventory_detail', pk=item.pk)
    else:
        form = InventoryCreateForm()

    return render(request, 'inventory/create.html', {'form': form})


def inventory_edit(request, pk):
    item = get_object_or_404(InventoryItem, pk=pk)
    if request.method == 'POST':
        form = InventoryEditForm(request.POST, instance=item)
        if form.is_valid():
            item = form.save()
            return redirect('inventory_detail', pk=item.pk)
    else:
        form = InventoryEditForm(instance=item)

    return render(request, 'inventory/edit.html', {'form': form, 'item': item})


def inventory_detail(request, pk):
    item = get_object_or_404(InventoryItem, pk=pk)
    rental_history = (
        RentalItem.objects
        .select_related('rental', 'rental__customer')
        .filter(item=item)
        .order_by('-rental__start_at')
    )
    qr_data_uri = get_inventory_qr_data_uri(item)
    return render(
        request,
        'inventory/detail.html',
        {
            'item': item,
            'rental_history': rental_history,
            'qr_data_uri': qr_data_uri,
        },
    )


def inventory_scan_lookup(request, token):
    item = get_object_or_404(InventoryItem, qr_token=token)
    return redirect('inventory_detail', pk=item.pk)


@require_POST
def inventory_to_service(request, pk):
    try:
        change_item_status(pk, 'service')
    except ValidationError as exc:
        messages.error(request, exc.message)

    return redirect('inventory_list')


@require_POST
def inventory_to_available(request, pk):
    try:
        change_item_status(pk, 'available')
    except ValidationError as exc:
        messages.error(request, exc.message)

    return redirect('inventory_list')


@require_POST
@manager_required
def inventory_write_off(request, pk):
    try:
        write_off_item(pk)
    except ValidationError as exc:
        messages.error(request, exc.message)

    return redirect('inventory_detail', pk=pk)
