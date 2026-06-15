from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Max
from .forms import ProductForm, CustomUserCreationForm, CheckoutAddressForm, AccountProfileForm
from .models import Product, CartItem, Category, Order, ReturnRequest, UserProfile


def get_session_key(request):
    session_key = request.session.session_key
    if not session_key:
        request.session.save()
        session_key = request.session.session_key
    return session_key


def get_cart_items(request):
    if request.user.is_authenticated:
        return CartItem.objects.filter(user=request.user)
    return CartItem.objects.filter(session_key=get_session_key(request))


def get_shipping_cost(profile):
    if not profile:
        return 0

    regency = (profile.regency or '').strip().lower()
    province = (profile.province or '').strip().lower()

    if 'purwokerto' in regency:
        return 10000
    if province == 'jawa tengah':
        return 15000
    if province in ['d.i. yogyakarta', 'diyogyakarta', 'di yogyakarta', 'daerah istimewa yogyakarta', 'yogyakarta']:
        return 18000
    if province == 'jawa barat':
        return 22000
    if province == 'banten':
        return 25000
    if province == 'dki jakarta':
        return 30000
    if province == 'jawa timur':
        return 25000
    if province in ['bali', 'nusa tenggara barat', 'ntb', 'nusa tenggara timur', 'ntt']:
        return 45000
    if any(key in province for key in ['sumatera', 'riau', 'jambi', 'lampung', 'bengkulu', 'bangka belitung', 'kepulauan riau']):
        return 60000
    if 'kalimantan' in province:
        return 70000
    if 'sulawesi' in province or province == 'gorontalo':
        return 70000
    if 'maluku' in province or 'papua' in province:
        return 90000
    return 80000


def generate_unique_code_for_next_order():
    next_id = (Order.objects.aggregate(max_id=Max('id'))['max_id'] or 0) + 1
    return int(str(next_id).zfill(3)[-3:])


def get_stock_warnings(cart_items):
    warnings = []
    for item in cart_items.select_related('product'):
        stock = item.product.stock
        if item.quantity > stock:
            if stock > 0:
                warnings.append({
                    'message': f"Stok untuk {item.product.name} hanya tersedia {stock} unit. Mohon kurangi jumlah pembelian.",
                    'available': stock,
                })
            else:
                warnings.append({
                    'message': f"Stok untuk {item.product.name} habis. Harap hapus produk ini dari keranjang.",
                    'available': stock,
                })
    return warnings


def transfer_session_cart_to_user(request):
    if not request.user.is_authenticated:
        return
    session_key = request.session.session_key
    if not session_key:
        return

    session_items = CartItem.objects.filter(session_key=session_key)
    for item in session_items:
        existing_item, created = CartItem.objects.get_or_create(
            user=request.user,
            product=item.product,
            defaults={'quantity': item.quantity}
        )
        if not created:
            existing_item.quantity += item.quantity
            existing_item.save()
    session_items.delete()


def landing_view(request):
    products = Product.objects.all()
    return render(request, 'landing.html', {'products': products})


def logout_view(request):
    logout(request)
    return redirect('store:landing')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('store:dashboard')
    form = CustomUserCreationForm()
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            raw_password = form.cleaned_data.get('password1')
            user = authenticate(request, username=user.username, password=raw_password)
            if user is not None:
                login(request, user)
                transfer_session_cart_to_user(request)
            return redirect('store:dashboard')
    return render(request, 'register.html', {'form': form})


@login_required
def account_view(request):
    profile = getattr(request.user, 'profile', None)
    if not profile:
        profile = UserProfile(user=request.user)

    success_message = None
    if request.method == 'POST':
        form = AccountProfileForm(request.POST, instance=profile, user=request.user)
        if form.is_valid():
            form.save()
            success_message = 'Data akun berhasil diperbarui.'
    else:
        form = AccountProfileForm(instance=profile, user=request.user)

    user_orders = list(Order.objects.filter(user=request.user).order_by('created_at'))
    for index, order in enumerate(user_orders, start=1):
        order.user_order_number = index
    orders = list(reversed(user_orders))

    return render(request, 'account.html', {
        'form': form,
        'orders': orders,
        'success_message': success_message,
    })


@login_required
def dashboard(request):
    products = Product.objects.all()[:12]
    return render(request, 'home.html', {'products': products})


@staff_member_required
def product_create(request):
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            return redirect('store:dashboard')
    else:
        form = ProductForm()
    return render(request, 'product_form.html', {'form': form, 'title': 'Tambah Produk'})


@staff_member_required
def product_edit(request, slug):
    product = get_object_or_404(Product, slug=slug)
    if request.method == 'POST':
        if request.POST.get('delete_product'):
            product.delete()
            return redirect('store:dashboard')
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            return redirect('store:dashboard')
    else:
        form = ProductForm(instance=product)
    return render(request, 'product_form.html', {'form': form, 'title': 'Edit Produk'})


@login_required
def add_to_cart(request, slug):
    product = get_object_or_404(Product, slug=slug)
    item, created = CartItem.objects.get_or_create(
        user=request.user,
        product=product,
        defaults={'quantity': 1}
    )
    if not created:
        item.quantity += 1
        item.save()
    return redirect(request.META.get('HTTP_REFERER', 'store:landing'))


def cart_view(request):
    cart_items = get_cart_items(request)
    total = sum(item.product.price * item.quantity for item in cart_items)
    return render(request, 'cart.html', {'cart_items': cart_items, 'cart_total': total})


@login_required
def checkout_view(request):
    cart_items = get_cart_items(request)
    if not cart_items.exists():
        return redirect('store:cart')

    profile = getattr(request.user, 'profile', None)
    form = CheckoutAddressForm(instance=profile)
    form_saved = False

    if request.method == 'POST':
        form = CheckoutAddressForm(request.POST, instance=profile)
        if form.is_valid():
            profile = form.save(commit=False)
            profile.user = request.user
            profile.save()
            form_saved = True

    stock_warnings = get_stock_warnings(cart_items)
    subtotal = sum(item.product.price * item.quantity for item in cart_items)
    shipping_cost = get_shipping_cost(profile)
    unique_code = generate_unique_code_for_next_order()
    return render(request, 'checkout.html', {
        'cart_items': cart_items,
        'cart_total': subtotal,
        'shipping_cost': shipping_cost,
        'profile': profile,
        'order_total': subtotal + shipping_cost,
        'unique_code': unique_code,
        'estimated_total_with_code': subtotal + shipping_cost + unique_code,
        'form': form,
        'form_saved': form_saved,
        'stock_warnings': stock_warnings,
    })


@login_required
def payment_view(request):
    cart_items = get_cart_items(request)
    if not cart_items.exists():
        return redirect('store:cart')

    stock_warnings = get_stock_warnings(cart_items)
    subtotal = sum(item.product.price * item.quantity for item in cart_items)
    profile = getattr(request.user, 'profile', None)
    shipping_cost = get_shipping_cost(profile)
    order_total = subtotal + shipping_cost

    payment_method_key = request.POST.get('payment_method') or request.GET.get('payment_method') or 'qris'
    payment_method_labels = {
        'qris': 'QRIS',
        'va': 'Virtual Account',
        'bank_transfer': 'Transfer Bank',
    }
    payment_method = payment_method_labels.get(payment_method_key, 'QRIS')

    payment_info = {
        'qris': {
            'headline': 'Scan QRIS untuk menyelesaikan pembayaran',
            'description': 'Gunakan aplikasi dompet digital Anda untuk memindai kode QR di bawah ini.',
            'detail_label': 'Kode QRIS',
            'detail_value': 'QR-9812-7321-1456',
            'note': 'Pastikan jumlah transfer sama dengan total tagihan.',
        },
        'va': {
            'headline': 'Bayar melalui Virtual Account',
            'description': 'Gunakan nomor VA untuk melakukan transfer melalui internet banking atau mobile banking.',
            'detail_label': 'Nomor VA',
            'detail_value': 'VA1234567890',
            'note': 'Pilih metode bank VA saat melakukan transfer.',
        },
        'bank_transfer': {
            'headline': 'Bayar lewat Transfer Bank',
            'description': 'Transfer ke rekening bank berikut dan konfirmasi pembayaran segera.',
            'detail_label': 'Rekening Bank',
            'detail_value': 'Bank BCA 123-456-7890 a.n. Variety Store',
            'note': 'Simak instruksi bank untuk konfirmasi otomatis.',
        },
    }
    selected_payment_info = payment_info.get(payment_method_key, payment_info['qris'])

    unique_code = generate_unique_code_for_next_order()
    context = {
        'cart_items': cart_items,
        'cart_total': subtotal,
        'shipping_cost': shipping_cost,
        'order_total': order_total,
        'billing_total': order_total + unique_code,
        'unique_code': str(unique_code).zfill(3),
        'midtrans_code': 'MT-INV-981273',
        'payment_method': payment_method,
        'payment_method_key': payment_method_key,
        'payment_info': selected_payment_info,
        'stock_warnings': stock_warnings,
        'stock_issue': bool(stock_warnings),
    }

    if request.method == 'POST' and request.POST.get('confirm_payment'):
        if stock_warnings:
            return render(request, 'payment.html', context)

        with transaction.atomic():
            order = Order.objects.create(user=request.user, paid=True, shipping_cost=shipping_cost, status='processing')
            for item in cart_items.select_related('product'):
                product = item.product
                product.stock = max(0, product.stock - item.quantity)
                product.save()
            cart_items.delete()
        final_total = order_total + order.unique_code
        return render(request, 'checkout_success.html', {
            'order': order,
            'total': final_total,
            'shipping_cost': shipping_cost,
            'unique_code': order.unique_code_str,
        })

    return render(request, 'payment.html', context)


def login_view(request):
    next_page = request.POST.get('next') or request.GET.get('next')
    if request.user.is_authenticated:
        return redirect(next_page or 'store:dashboard')
    error = None
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            transfer_session_cart_to_user(request)
            return redirect(next_page or 'store:dashboard')
        else:
            error = 'Nama pengguna atau kata sandi salah.'
    return render(request, 'login.html', {'error': error, 'next': next_page})


@login_required
def order_tracking_view(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    return render(request, 'order_tracking.html', {'order': order})


@staff_member_required
def return_review(request):
    return_requests = ReturnRequest.objects.select_related('order', 'user').order_by('-created_at')
    return render(request, 'return_review.html', {'return_requests': return_requests})


@staff_member_required
def return_review_action(request, return_id):
    return_request = get_object_or_404(ReturnRequest, id=return_id)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action in ['pending', 'approved', 'rejected']:
            return_request.status = action
            return_request.save()
    return redirect('store:return_review')


@staff_member_required
def order_management_view(request):
    orders = Order.objects.select_related('user').order_by('-created_at')
    return render(request, 'order_management.html', {'orders': orders})


@staff_member_required
def update_order_status(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    if request.method == 'POST':
        status = request.POST.get('status')
        if status in dict(Order.STATUS_CHOICES):
            order.status = status
            order.save()
    return redirect('store:order_management')


@login_required
def return_request_view(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    if not order.paid:
        return redirect('store:dashboard')

    existing_request = ReturnRequest.objects.filter(order=order).order_by('-created_at').first()
    error = None
    success = None
    reason = ''

    if existing_request:
        reason = existing_request.reason

    if request.method == 'POST':
        if existing_request:
            error = 'Anda sudah mengajukan retur untuk pesanan ini. Silakan tunggu hasil review admin.'
        else:
            reason = request.POST.get('reason', '').strip()
            agree = request.POST.get('agree_terms') == 'on'
            if not agree:
                error = 'Anda harus menyetujui syarat dan ketentuan retur.'
            elif not reason:
                error = 'Silakan jelaskan alasan retur Anda.'
            else:
                existing_request = ReturnRequest.objects.create(
                    order=order,
                    user=request.user,
                    reason=reason,
                    accepted_terms=agree,
                )
                success = 'Permintaan retur Anda telah dikirim. Tim kami akan memprosesnya segera.'

    return render(request, 'return_request.html', {
        'order': order,
        'error': error,
        'success': success,
        'reason': reason,
        'return_request': existing_request,
    })


def update_cart(request):
    if request.method == 'POST':
        item_id = request.POST.get('item_id')
        quantity = int(request.POST.get('quantity', 1))
        cart_items = get_cart_items(request)
        item = get_object_or_404(cart_items, id=item_id)
        if quantity > 0:
            item.quantity = quantity
            item.save()
        else:
            item.delete()
    return redirect('store:cart')


def remove_from_cart(request, item_id):
    cart_items = get_cart_items(request)
    item = get_object_or_404(cart_items, id=item_id)
    item.delete()
    return redirect('store:cart')


def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug)
    return render(request, 'product_detail.html', {'product': product})


def category_view(request, slug):
    category = get_object_or_404(Category, slug=slug)
    products = Product.objects.filter(category=category)
    return render(request, 'landing.html', {'products': products, 'active_category': category})
