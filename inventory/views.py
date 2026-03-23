from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from rentals.models import RentalItem

from .forms import InventoryCreateForm, InventoryEditForm
from .models import InventoryItem
from .selectors import get_filtered_inventory
from .services import change_item_status, get_inventory_qr_data_uri, get_inventory_qr_payload, write_off_item


def inventory_list(request):
    items = get_filtered_inventory(request.GET)
    filters = {
        'q': request.GET.get('q', ''),
        'status': request.GET.get('status', ''),
    }
    return render(request, 'inventory/list.html', {'items': items, 'filters': filters})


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
    qr_payload = get_inventory_qr_payload(item)
    qr_data_uri = get_inventory_qr_data_uri(item)
    return render(
        request,
        'inventory/detail.html',
        {
            'item': item,
            'rental_history': rental_history,
            'qr_payload': qr_payload,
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
def inventory_write_off(request, pk):
    try:
        write_off_item(pk)
    except ValidationError as exc:
        messages.error(request, exc.message)

    return redirect('inventory_detail', pk=pk)
