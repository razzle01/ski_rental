from django.shortcuts import render, redirect
from .models import Customer
from .forms import CustomerForm

def customers_list(request):
    customers = Customer.objects.all().order_by('-created_at')
    return render(request, 'customers/list.html', {'customers': customers})

def customer_create(request):
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('customers_list')
    else:
        form = CustomerForm()
    return render(request, 'customers/create.html', {'form': form})