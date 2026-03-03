from django.contrib import messages
from django.db.models import Prefetch
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Rental, RentalItem
from .forms import RentalForm
from .services import close_rental, create_rental, mark_item_service


def rental_create(request):
    if request.method == 'POST':
        form = RentalForm(request.POST)
        if form.is_valid():
            try:
                create_rental(
                    customer=form.cleaned_data['customer'],
                    deposit_type=form.cleaned_data['deposit_type'],
                    start_at=form.cleaned_data['start_at'],
                    selected_items=form.cleaned_data['items'],
                )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                return redirect('rental_list')
    else:
        form = RentalForm()

    return render(request, 'rentals/create.html', {'form': form})


def rental_list(request):
    rentals = Rental.objects.select_related('customer').order_by('-created_at')
    return render(request, 'rentals/list.html', {'rentals': rentals})


def rental_detail(request, pk):
    rental = get_object_or_404(
        Rental.objects.select_related('customer').prefetch_related(
            Prefetch('rentalitem_set', queryset=RentalItem.objects.select_related('item'))
        ),
        pk=pk,
    )
    rental_items = rental.rentalitem_set.all()
    return render(
        request,
        'rentals/detail.html',
        {
            'rental': rental,
            'rental_items': rental_items,
        },
    )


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
