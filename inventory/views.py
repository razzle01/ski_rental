from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .selectors import get_filtered_inventory
from .services import change_item_status


def inventory_list(request):
    items = get_filtered_inventory(request.GET)
    filters = {
        'q': request.GET.get('q', ''),
        'status': request.GET.get('status', ''),
    }
    return render(request, 'inventory/list.html', {'items': items, 'filters': filters})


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
