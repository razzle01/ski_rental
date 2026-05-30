from datetime import datetime

from django.contrib import messages
from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from customers.models import Customer

from config.filter_session import restore_filters
from inventory.models import InventoryItem
from inventory.recommendation import (
    estimate_binding_din,
    recommend_skis, recommend_snowboards,
    recommend_boots, recommend_poles,
    build_ski_sets, build_snowboard_sets,
)
from .models import Rental, RentalItem
from .forms import RentalEditForm, RentalForm
from .services import (
    cancel_rental,
    close_rental,
    create_rental,
    create_rental_with_customer_data,
    mark_item_service,
    normalize_local_phone,
    normalize_phone_code,
    remove_item_from_open_rental,
    resolve_inventory_item_from_scan_value,
    resolve_customer_by_phone,
    get_customer_sync_payload,
    get_customer_rider_payload,
    update_customer_rider_fields,
    update_open_rental,
    validate_item_available_for_rental,
)
from .selectors import get_filtered_rentals


def _format_breakdown_datetime(value):
    if not value:
        return value
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value)
        except ValueError:
            return value
    else:
        return value

    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    dt = timezone.localtime(dt)
    return dt.strftime('%d.%m.%Y %H:%M')


def _resolve_customer_from_id(raw_customer_id):
    if not raw_customer_id:
        return None
    try:
        customer_id = int(raw_customer_id)
    except (TypeError, ValueError):
        return None
    return Customer.objects.filter(pk=customer_id).first()


def _build_inventory_groups(form):
    selected_values = set(str(value) for value in (form['items'].value() or []))
    groups = {}
    for item in form.fields['items'].queryset:
        kind_key = item.kind
        kind_label = item.get_kind_display()
        groups.setdefault(kind_key, {'kind_label': kind_label, 'items': []})
        groups[kind_key]['items'].append(
            {
                'id': item.id,
                'label': f'{item.get_kind_display()} {item.brand} {item.model} {item.size}'.strip(),
                'checked': str(item.id) in selected_values,
                'image_url': item.image.url if item.image else '',
            }
        )

    return [
        {
            'kind_key': kind_key,
            'kind_label': payload['kind_label'],
            'items': payload['items'],
        }
        for kind_key, payload in groups.items()
    ]


def rental_create(request):
    raw_customer_id = request.GET.get('customer_id') if request.method == 'GET' else request.POST.get('customer_id')
    selected_customer = _resolve_customer_from_id(raw_customer_id)
    has_customer_context = bool(raw_customer_id)

    if request.method == 'POST':
        form = RentalForm(request.POST, locked_customer=selected_customer)
        if form.is_valid():
            rider_data = {
                'height_cm': form.cleaned_data.get('customer_height_cm'),
                'shoe_size': form.cleaned_data.get('customer_shoe_size'),
            }
            try:
                if has_customer_context:
                    if selected_customer is None:
                        form.add_error(None, 'Клиент не найден. Начните создание аренды снова из карточки клиента.')
                    else:
                        create_rental(
                            customer=selected_customer,
                            deposit_type=form.cleaned_data['deposit_type'],
                            start_at=form.cleaned_data['start_at'],
                            selected_items=form.cleaned_data['items'],
                        )
                        update_customer_rider_fields(selected_customer, rider_data)
                else:
                    create_rental_with_customer_data(
                        customer_data={
                            'name': form.cleaned_data['customer_name'],
                            'phone_code': form.cleaned_data['customer_phone_code'],
                            'phone': form.cleaned_data['customer_phone'],
                            'additional_info': form.cleaned_data['customer_additional_info'],
                            **rider_data,
                        },
                        deposit_type=form.cleaned_data['deposit_type'],
                        start_at=form.cleaned_data['start_at'],
                        selected_items=form.cleaned_data['items'],
                    )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                return redirect('rental_list')
    else:
        if has_customer_context and selected_customer is None:
            messages.error(request, 'Клиент для предзаполнения не найден. Открыта стандартная форма создания аренды.')
        form = RentalForm(locked_customer=selected_customer)

    return render(
        request,
        'rentals/create.html',
        {
            'form': form,
            'selected_customer': selected_customer,
            'inventory_groups': _build_inventory_groups(form),
        },
    )


@require_GET
def rental_customer_lookup(request):
    phone_code = normalize_phone_code(request.GET.get('phone_code'))
    phone = normalize_local_phone(request.GET.get('phone'))
    if not phone_code or not phone:
        return JsonResponse({'found': False})

    customer = resolve_customer_by_phone(phone_code, phone)
    if customer is None:
        return JsonResponse({'found': False})

    return JsonResponse(
        {
            'found': True,
            'customer': {
                'id': customer.id,
                'name': customer.name,
                'country': customer.country,
                'country_display': customer.get_country_display(),
                'phone_code': customer.phone_code,
                'phone': customer.phone,
                'full_phone': customer.full_phone,
                'additional_info': customer.additional_info or '',
                'customer_fields': get_customer_sync_payload(customer),
                'rider_fields': get_customer_rider_payload(customer),
            },
        }
    )


@require_GET
def rental_item_lookup(request):
    scan_value = request.GET.get('value', '')
    try:
        item = resolve_inventory_item_from_scan_value(scan_value)
        validate_item_available_for_rental(item)
    except ValidationError as exc:
        return JsonResponse({'ok': False, 'error': exc.message}, status=400)

    return JsonResponse(
        {
            'ok': True,
            'item': {
                'id': item.id,
                'inventory_code': item.inventory_code,
                'label': f'{item.get_kind_display()} {item.brand} {item.model} {item.size}'.strip(),
            },
        }
    )


_RENTALS_FILTER_KEYS = ['q', 'status', 'deposit_type', 'start_from', 'start_to', 'end_from', 'end_to']


def rental_list(request):
    response = restore_filters(request, _RENTALS_FILTER_KEYS, 'filters:rental_list')
    if response:
        return response

    filters = {
        'q': request.GET.get('q', ''),
        'status': request.GET.get('status', ''),
        'deposit_type': request.GET.get('deposit_type', ''),
        'start_from': request.GET.get('start_from', ''),
        'start_to': request.GET.get('start_to', ''),
        'end_from': request.GET.get('end_from', ''),
        'end_to': request.GET.get('end_to', ''),
    }
    qs = get_filtered_rentals(request.GET)
    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'rentals/list.html', {
        'rentals': page_obj,
        'page_obj': page_obj,
        'page_query_string': params.urlencode(),
        'filters': filters,
    })


def rental_detail(request, pk):
    rental = get_object_or_404(
        Rental.objects.select_related('customer').prefetch_related(
            Prefetch('rentalitem_set', queryset=RentalItem.objects.select_related('item'))
        ),
        pk=pk,
    )
    rental_items = rental.rentalitem_set.all()
    breakdown = rental.breakdown or {}
    if breakdown:
        breakdown = dict(breakdown)
        breakdown['start_at'] = _format_breakdown_datetime(breakdown.get('start_at'))
        breakdown['end_at'] = _format_breakdown_datetime(breakdown.get('end_at'))
        breakdown['calculation_start'] = _format_breakdown_datetime(breakdown.get('calculation_start'))
    return render(
        request,
        'rentals/detail.html',
        {
            'rental': rental,
            'rental_items': rental_items,
            'debug': settings.DEBUG,
            'breakdown': breakdown,
        },
    )


def rental_edit(request, pk):
    rental = get_object_or_404(Rental, pk=pk)
    if rental.status != 'open':
        messages.error(request, 'Редактировать можно только открытую аренду.')
        return redirect('rental_detail', pk=pk)

    if request.method == 'POST':
        # Capture original values before ModelForm._post_clean overwrites the instance.
        original_deposit = rental.deposit_type
        original_start = rental.start_at

        form = RentalEditForm(request.POST, instance=rental)
        # Run full validation but tolerate errors on fields the user did not touch.
        form.full_clean()

        # changed_data is computed against initial values rendered by the widget,
        # so it reflects what the user actually edited in the form.
        touched = set(form.changed_data)

        # Drop validation errors for fields the user did not touch — they
        # carry whatever was pre-filled and we keep the existing value as-is.
        for field_name in ('deposit_type', 'start_at'):
            if field_name not in touched and field_name in form.errors:
                del form.errors[field_name]

        if not form.errors:
            new_deposit = original_deposit
            new_start = original_start

            if 'deposit_type' in touched:
                new_deposit = form.cleaned_data['deposit_type']

            if 'start_at' in touched:
                submitted_start = form.cleaned_data['start_at']
                # If the change is only in sub-minute precision (widget round-trip),
                # keep the original value to avoid spurious microsecond resets.
                current_minute = timezone.localtime(original_start).replace(
                    second=0, microsecond=0
                )
                submitted_minute = timezone.localtime(submitted_start).replace(
                    second=0, microsecond=0
                )
                if current_minute != submitted_minute:
                    new_start = submitted_start

            if new_deposit != original_deposit or new_start != original_start:
                try:
                    update_open_rental(
                        rental,
                        deposit_type=new_deposit,
                        start_at=new_start,
                    )
                except ValidationError as exc:
                    form.add_error(None, exc.message)
                else:
                    messages.success(request, 'Аренда обновлена.')
                    return redirect('rental_detail', pk=pk)
            else:
                return redirect('rental_detail', pk=pk)
    else:
        form = RentalEditForm(instance=rental)

    rental_items = rental.rentalitem_set.select_related('item')
    can_remove_items = rental_items.count() > 1
    return render(
        request,
        'rentals/edit.html',
        {
            'rental': rental,
            'form': form,
            'rental_items': rental_items,
            'can_remove_items': can_remove_items,
        },
    )


@require_POST
def rental_cancel(request, pk):
    rental = get_object_or_404(Rental, pk=pk)
    try:
        cancel_rental(rental)
    except ValidationError as exc:
        messages.error(request, exc.message)
    return redirect('rental_list')


@require_POST
def rental_item_remove(request, pk, item_id):
    try:
        remove_item_from_open_rental(pk, item_id)
    except ValidationError as exc:
        messages.error(request, exc.message)
    else:
        messages.success(request, 'Предмет удален из аренды.')
    return redirect('rental_edit', pk=pk)



@require_POST
def rental_adjust_price(request, pk):
    rental = get_object_or_404(Rental, pk=pk, status='closed')
    raw = request.POST.get('adjusted_price', '').strip()
    comment = request.POST.get('adjusted_price_comment', '').strip()
    if not raw:
        rental.adjusted_price = None
        rental.adjusted_price_comment = ''
    else:
        try:
            from decimal import Decimal, InvalidOperation
            value = Decimal(raw.replace(',', '.'))
            if value < 0:
                raise ValueError
            rental.adjusted_price = value
            rental.adjusted_price_comment = comment
        except (InvalidOperation, ValueError):
            messages.error(request, 'Некорректная сумма.')
            return redirect('rental_detail', pk=pk)
    rental.save(update_fields=['adjusted_price', 'adjusted_price_comment'])
    return redirect('rental_detail', pk=pk)


@require_POST
def rental_close(request, pk):
    rental = get_object_or_404(Rental, pk=pk)
    try:
        close_rental(rental)
    except ValidationError as exc:
        messages.error(request, exc.message)
    return redirect('rental_detail', pk=rental.pk)


@require_POST
def rental_item_service(request, pk, item_id):
    try:
        mark_item_service(pk, item_id)
    except ValidationError as exc:
        messages.error(request, exc.message)

    return redirect('rental_detail', pk=pk)


@require_GET
def rental_recommendation(request):
    try:
        height = int(request.GET['height'])
        weight = int(request.GET['weight'])
        level = request.GET['level']
        shoe_size = float(request.GET['shoe_size'])
    except (KeyError, ValueError):
        return JsonResponse({'ok': False, 'error': 'Укажите height, weight, level, shoe_size.'}, status=400)

    if level not in ('beginner', 'intermediate', 'advanced'):
        return JsonResponse({'ok': False, 'error': 'Недопустимое значение level.'}, status=400)

    style = request.GET.get('style', '').strip() or None
    if style and style not in ('piste', 'universal', 'freeride'):
        return JsonResponse({'ok': False, 'error': 'Недопустимое значение style.'}, status=400)

    available = list(InventoryItem.objects.filter(status='available'))
    by_kind = {}
    for item in available:
        by_kind.setdefault(item.kind, []).append(item)

    skis       = recommend_skis(height, level, by_kind.get('ski', []), weight_kg=weight, style=style)
    boards     = recommend_snowboards(height, level, by_kind.get('snowboard', []), weight_kg=weight, style=style)
    ski_boots  = recommend_boots(shoe_size, by_kind.get('boots', []))
    sb_boots   = recommend_boots(shoe_size, by_kind.get('snowboard_boots', []))
    poles      = recommend_poles(height, by_kind.get('poles', []))

    return JsonResponse({
        'ok': True,
        'binding_din': estimate_binding_din(weight, height_cm=height, level=level, style=style),
        'ski_sets':        build_ski_sets(skis, ski_boots, poles),
        'snowboard_sets':  build_snowboard_sets(boards, sb_boots),
    })
