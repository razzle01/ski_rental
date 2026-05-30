import json

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.authz import manager_required
from config.filter_session import restore_filters
from rentals.models import RentalItem

from .forms import InventoryCategoryForm, InventoryCreateForm, InventoryEditForm
from .models import InventoryCategory, InventoryItem
from .selectors import get_filtered_inventory
from .services import change_item_status, get_inventory_qr_data_uri, write_off_item

_KIND_FILTER_KEYS = ['q', 'price_min', 'price_max', 'status']


def _get_category_configs_json():
    configs = {
        cat.code: cat.field_config()
        for cat in InventoryCategory.objects.all()
    }
    return json.dumps(configs)


def _get_cat_config(kind):
    try:
        return InventoryCategory.objects.get(code=kind).field_config()
    except InventoryCategory.DoesNotExist:
        return None

_STATUS_LABELS = {
    'available': 'Доступно',
    'rented': 'В аренде',
    'service': 'Сервис',
    'written_off': 'Списан',
}


def _kind_image_url(code):
    sample = (
        InventoryItem.objects
        .filter(kind=code, image__isnull=False)
        .exclude(image='')
        .first()
    )
    return sample.image.url if sample else None


def inventory_list(request):
    kinds_data = []
    for cat in InventoryCategory.objects.all():
        total = InventoryItem.objects.filter(kind=cat.code).count()
        available = InventoryItem.objects.filter(kind=cat.code, status='available').count()
        image_url = cat.image.url if cat.image else _kind_image_url(cat.code)
        kinds_data.append({
            'code': cat.code,
            'label': cat.label,
            'total': total,
            'available': available,
            'image_url': image_url,
        })
    return render(request, 'inventory/categories.html', {'kinds': kinds_data})


def inventory_category_cover(request, kind):
    cat = get_object_or_404(InventoryCategory, code=kind)
    if request.method == 'POST' and request.FILES.get('image'):
        cat.image = request.FILES['image']
        cat.save()
        return redirect('inventory_list')
    return render(request, 'inventory/category_cover.html', {
        'kind': kind,
        'kind_label': cat.label,
    })


def inventory_category_edit(request, kind):
    cat = get_object_or_404(InventoryCategory, code=kind)
    if request.method == 'POST':
        form = InventoryCategoryForm(request.POST, request.FILES, instance=cat)
        if form.is_valid():
            form.save()
            return redirect('inventory_list')
    else:
        form = InventoryCategoryForm(instance=cat)
    return render(request, 'inventory/category_edit.html', {
        'form': form,
        'kind': kind,
        'kind_label': cat.label,
    })


def inventory_kind_list(request, kind):
    cat = get_object_or_404(InventoryCategory, code=kind)
    kind_label = cat.label
    cat_config = cat.field_config()

    session_key = f'filters:inventory_kind_list:{kind}'

    response = restore_filters(request, _KIND_FILTER_KEYS, session_key)
    if response:
        return response

    filters = {
        'q': request.GET.get('q', ''),
        'price_min': request.GET.get('price_min', ''),
        'price_max': request.GET.get('price_max', ''),
        'status': request.GET.get('status', ''),
    }
    filter_options = {
        'status': list(_STATUS_LABELS.items()),
    }

    params = request.GET.copy()
    params['kind'] = kind
    qs = get_filtered_inventory(params)
    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    url_params = request.GET.copy()
    url_params.pop('page', None)

    has_width = cat_config['width']
    col_count = (
        1
        + (1 if cat_config['brand'] else 0)
        + (1 if cat_config['model'] else 0)
        + (1 if cat_config['size'] else 0)
        + (1 if cat_config.get('length') else 0)
        + (1 if cat_config['width'] else 0)
        + 3
    )

    return render(request, 'inventory/kind_list.html', {
        'items': page_obj,
        'page_obj': page_obj,
        'page_query_string': url_params.urlencode(),
        'filters': filters,
        'filter_options': filter_options,
        'kind': kind,
        'kind_label': kind_label,
        'has_width': has_width,
        'cat_config': cat_config,
        'col_count': col_count,
        'status_labels': _STATUS_LABELS,
    })


def inventory_create(request):
    if request.method == 'POST':
        form = InventoryCreateForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save()
            return redirect('inventory_detail', pk=item.pk)
    else:
        form = InventoryCreateForm()

    return render(request, 'inventory/create.html', {
        'form': form,
        'category_configs_json': _get_category_configs_json(),
    })


def inventory_edit(request, pk):
    item = get_object_or_404(InventoryItem, pk=pk)
    if request.method == 'POST':
        form = InventoryEditForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            item = form.save()
            return redirect('inventory_detail', pk=item.pk)
    else:
        form = InventoryEditForm(instance=item)

    return render(request, 'inventory/edit.html', {
        'form': form,
        'item': item,
        'category_configs_json': _get_category_configs_json(),
    })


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
            'cat_config': _get_cat_config(item.kind),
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


def inventory_category_create(request):
    if request.method == 'POST':
        form = InventoryCategoryForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Категория добавлена.')
            return redirect('inventory_list')
    else:
        form = InventoryCategoryForm()
    return render(request, 'inventory/category_create.html', {'form': form})


@require_POST
@manager_required
def inventory_write_off(request, pk):
    try:
        write_off_item(pk)
    except ValidationError as exc:
        messages.error(request, exc.message)

    return redirect('inventory_detail', pk=pk)
