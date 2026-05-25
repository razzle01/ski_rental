import json

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from config.authz import manager_required
from config.filter_session import restore_filters
from rentals.models import RentalItem

from .forms import InventoryCategoryForm, InventoryCreateForm, InventoryEditForm
from .models import CategoryCover, InventoryCategory, InventoryItem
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
    builtin_kinds = {code for code, _ in InventoryItem.TYPE_CHOICES}
    if kind in builtin_kinds:
        return None
    try:
        return InventoryCategory.objects.get(code=kind).field_config()
    except InventoryCategory.DoesNotExist:
        return None

_KIND_ICONS = {
    'ski': '🎿',
    'boots': '👢',
    'poles': '🏒',
    'helmet': '⛑️',
    'goggles': '🥽',
    'snowboard': '🏂',
    'snowboard_boots': '👟',
}

_KIND_LABELS_PLURAL = {
    'ski': 'Лыжи',
    'boots': 'Ботинки',
    'poles': 'Палки',
    'helmet': 'Шлемы',
    'goggles': 'Маски',
    'snowboard': 'Сноуборды',
    'snowboard_boots': 'Ботинки сноубордические',
}

_WIDTH_KINDS = {'ski', 'snowboard'}
_STATUS_LABELS = {
    'available': 'Доступно',
    'rented': 'В аренде',
    'service': 'Сервис',
    'written_off': 'Списан',
}


def _kind_image_url(code, covers):
    if code in covers:
        return covers[code]
    sample = (
        InventoryItem.objects
        .filter(kind=code, image__isnull=False)
        .exclude(image='')
        .first()
    )
    return sample.image.url if sample else None


def inventory_list(request):
    covers = {c.kind: c.image.url for c in CategoryCover.objects.all() if c.image}
    kinds_data = []

    for code, label in InventoryItem.TYPE_CHOICES:
        total = InventoryItem.objects.filter(kind=code).count()
        available = InventoryItem.objects.filter(kind=code, status='available').count()
        kinds_data.append({
            'code': code,
            'label': _KIND_LABELS_PLURAL.get(code, label),
            'total': total,
            'available': available,
            'image_url': _kind_image_url(code, covers),
        })

    for cat in InventoryCategory.objects.all():
        total = InventoryItem.objects.filter(kind=cat.code).count()
        available = InventoryItem.objects.filter(kind=cat.code, status='available').count()
        image_url = cat.image.url if cat.image else _kind_image_url(cat.code, {})
        kinds_data.append({
            'code': cat.code,
            'label': cat.label,
            'total': total,
            'available': available,
            'image_url': image_url,
        })

    return render(request, 'inventory/categories.html', {'kinds': kinds_data})


def inventory_category_cover(request, kind):
    builtin_kinds = dict(InventoryItem.TYPE_CHOICES)
    custom_cats = {c.code: c for c in InventoryCategory.objects.all()}

    if kind not in builtin_kinds and kind not in custom_cats:
        raise Http404

    if kind in builtin_kinds:
        kind_label = builtin_kinds[kind]
        if request.method == 'POST' and request.FILES.get('image'):
            cover, _ = CategoryCover.objects.get_or_create(kind=kind)
            cover.image = request.FILES['image']
            cover.save()
            return redirect('inventory_list')
    else:
        cat = custom_cats[kind]
        kind_label = cat.label
        if request.method == 'POST' and request.FILES.get('image'):
            cat.image = request.FILES['image']
            cat.save()
            return redirect('inventory_list')

    return render(request, 'inventory/category_cover.html', {
        'kind': kind,
        'kind_label': kind_label,
    })


def inventory_kind_list(request, kind):
    builtin_kinds = dict(InventoryItem.TYPE_CHOICES)
    custom_cats = {c.code: c.label for c in InventoryCategory.objects.all()}
    valid_kinds = set(builtin_kinds) | set(custom_cats)
    if kind not in valid_kinds:
        raise Http404

    if kind in builtin_kinds:
        kind_label = _KIND_LABELS_PLURAL.get(kind, builtin_kinds[kind])
    else:
        kind_label = custom_cats[kind]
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

    cat_config = _get_cat_config(kind)
    has_width = (kind in _WIDTH_KINDS) if cat_config is None else cat_config['width']

    if cat_config is None:
        col_count = 1 + 2 + (2 if has_width else 1) + 3  # img, brand+model, size[+width], price+status+actions
    else:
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
