import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from store.forms import CategoryForm, ProductForm, QuickStockForm
from store.models import Category, InventoryLog, Product, ProductImage

from .decorators import owner_required
from .forms import OwnerLoginForm


def owner_login(request):
    session_key = "owner_login_attempts"
    state = request.session.get(session_key, {"count": 0, "locked_until": 0})
    locked = state.get("locked_until", 0) > time.time()
    form = OwnerLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if locked:
            messages.error(request, "Too many failed sign-in attempts. Please wait before trying again.")
        else:
            user = authenticate(
                request, username=form.cleaned_data["username"], password=form.cleaned_data["password"]
            )
            if user is not None and user.is_active and user.is_staff:
                request.session.pop(session_key, None)
                login(request, user)
                target = request.POST.get("next") or request.GET.get("next") or "/owner/dashboard/"
                if not target.startswith("/owner/") or not url_has_allowed_host_and_scheme(
                    target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
                ):
                    target = "/owner/dashboard/"
                return redirect(target)
            count = state.get("count", 0) + 1
            state = {"count": count, "locked_until": 0}
            if count >= settings.LOGIN_ATTEMPT_LIMIT:
                state = {"count": 0, "locked_until": time.time() + settings.LOGIN_LOCKOUT_SECONDS}
                messages.error(request, "Too many failed sign-in attempts. Please wait before trying again.")
            else:
                messages.error(request, "The username or password was not recognized.")
            request.session[session_key] = state
    elif locked:
        messages.error(request, "Too many failed sign-in attempts. Please wait before trying again.")
    return render(request, "owner/login.html", {
        "form": form,
        "next": request.POST.get("next", request.GET.get("next", "")),
        "locked": locked,
        "seo_title": "Owner sign in | BBC ENTERPRISES",
        "seo_description": "Secure sign-in for the BBC ENTERPRISES owner workspace.",
    })


@owner_required
@require_POST
def owner_logout(request):
    logout(request)
    messages.success(request, "You have signed out.")
    return redirect("accounts:login")


@owner_required
def dashboard(request):
    products = Product.objects.all()
    return render(request, "owner/dashboard.html", {
        "total_products": products.count(),
        "active_products": products.filter(status=Product.Status.ACTIVE).count(),
        "out_of_stock": products.filter(stock_quantity=0).count(),
        "low_stock": products.filter(stock_quantity__gt=0, stock_quantity__lte=settings.LOW_STOCK_THRESHOLD).count(),
        "total_categories": Category.objects.count(),
        "recent_products": products.select_related("category").order_by("-created_at")[:6],
        "low_stock_products": products.filter(stock_quantity__lte=settings.LOW_STOCK_THRESHOLD).select_related("category").order_by("stock_quantity")[:8],
    })


@owner_required
def product_list(request):
    items = Product.objects.select_related("category")
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    status = request.GET.get("status", "")
    stock_state = request.GET.get("stock", "")
    if query:
        items = items.filter(Q(name__icontains=query) | Q(sku__icontains=query))
    if category_id.isdigit():
        items = items.filter(category_id=category_id)
    if status in Product.Status.values:
        items = items.filter(status=status)
    if stock_state == "out":
        items = items.filter(stock_quantity=0)
    elif stock_state == "low":
        items = items.filter(stock_quantity__gt=0, stock_quantity__lte=settings.LOW_STOCK_THRESHOLD)
    elif stock_state == "in":
        items = items.filter(stock_quantity__gt=settings.LOW_STOCK_THRESHOLD)
    return render(request, "owner/products.html", {
        "products": items.order_by("-updated_at"),
        "categories": Category.objects.all(),
        "query": query, "selected_category": category_id,
        "selected_status": status, "selected_stock": stock_state,
    })


@owner_required
def product_form(request, product_id=None):
    instance = get_object_or_404(Product, pk=product_id) if product_id else None
    previous_stock = instance.stock_quantity if instance else 0
    form = ProductForm(request.POST or None, request.FILES or None, instance=instance)
    gallery_files = request.FILES.getlist("gallery_images")
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            product = form.save(commit=False)
            action = request.POST.get("action")
            if action == "draft":
                product.status = Product.Status.DRAFT
            elif action == "publish":
                product.status = Product.Status.ACTIVE
            product.save()
            form.save_m2m()
            delta = product.stock_quantity - previous_stock
            if instance is None or delta:
                InventoryLog.objects.create(
                    product=product, quantity_change=delta,
                    reason="Initial stock" if instance is None else "Stock updated from product form",
                    changed_by=request.user,
                )
            for image_file in gallery_files:
                image = ProductImage(product=product, image=image_file, alt_text=product.name)
                try:
                    image.full_clean()
                except ValidationError as error:
                    form.add_error(None, error)
                    transaction.set_rollback(True)
                    break
                image.save()
            else:
                messages.success(request, "Product saved successfully.")
                return redirect("accounts:products")
    existing_images = instance.images.all() if instance else []
    return render(request, "owner/product_form.html", {
        "form": form, "product": instance, "existing_images": existing_images,
    })


@owner_required
def product_delete(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    if request.method == "POST":
        product.delete()
        messages.success(request, "Product deleted.")
        return redirect("accounts:products")
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    return render(request, "owner/product_delete.html", {"product": product})


@owner_required
@require_POST
def product_stock(request, product_id):
    form = QuickStockForm(request.POST)
    product = get_object_or_404(Product, pk=product_id)
    if not form.is_valid():
        messages.error(request, "Enter a valid stock quantity of zero or more.")
        return redirect("accounts:products")
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=product.pk)
        old_stock = product.stock_quantity
        product.stock_quantity = form.cleaned_data["stock_quantity"]
        product.save(update_fields=["stock_quantity", "updated_at"])
        delta = product.stock_quantity - old_stock
        if delta:
            InventoryLog.objects.create(
                product=product, quantity_change=delta,
                reason="Quick stock update", changed_by=request.user,
            )
    messages.success(request, f"Stock updated for {product.name}.")
    return redirect("accounts:products")


@owner_required
def category_list(request):
    if request.method == "POST":
        category_id = request.POST.get("category_id")
        category = get_object_or_404(Category, pk=category_id)
        action = request.POST.get("action")
        if action == "toggle":
            category.is_active = not category.is_active
            category.save(update_fields=["is_active"])
            messages.success(request, "Category visibility updated.")
        elif action == "delete":
            if category.products.exists():
                messages.error(request, "Remove or move this category's products before deleting it.")
            else:
                category.delete()
                messages.success(request, "Category deleted.")
        return redirect("accounts:categories")
    form = CategoryForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and not request.POST.get("category_id") and form.is_valid():
        form.save()
        messages.success(request, "Category added.")
        return redirect("accounts:categories")
    return render(request, "owner/categories.html", {
        "categories": Category.objects.all().order_by("name"), "form": form,
    })


@owner_required
def category_edit(request, category_id):
    category = get_object_or_404(Category, pk=category_id)
    form = CategoryForm(request.POST or None, request.FILES or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category updated.")
        return redirect("accounts:categories")
    return render(request, "owner/category_form.html", {"form": form, "category": category})


@owner_required
@require_POST
def product_image_delete(request, product_id, image_id):
    image = get_object_or_404(ProductImage, pk=image_id, product_id=product_id)
    image.delete()
    messages.success(request, "Product image removed.")
    return redirect("accounts:product_edit", product_id=product_id)
