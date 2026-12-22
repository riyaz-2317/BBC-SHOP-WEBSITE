import json

from django.core.paginator import Paginator
from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import ensure_csrf_cookie

from .models import Category, Product


def home(request):
    active = Product.objects.filter(status=Product.Status.ACTIVE).select_related("category")
    categories = Category.objects.filter(is_active=True, products__status=Product.Status.ACTIVE).distinct()
    return render(request, "home.html", {
        "seo_title": "BBC ENTERPRISES | Toys and Gifts in Ponnur",
        "seo_description": (
            "Discover toys, gifts and delightful finds at BBC ENTERPRISES on SPP Road "
            "in Ponnur, Andhra Pradesh."
        ),
        "categories": categories,
        "new_arrivals": active.filter(is_new_arrival=True)[:14],
        "featured_products": active.filter(is_featured=True)[:8],
    })


def products(request):
    items = Product.objects.filter(status=Product.Status.ACTIVE).select_related("category")
    query = request.GET.get("q", "").strip()
    category_slug = request.GET.get("category", "").strip()
    sort = request.GET.get("sort", "newest")
    if query:
        items = items.filter(Q(name__icontains=query) | Q(description__icontains=query) | Q(sku__icontains=query))
    if category_slug:
        items = items.filter(category__slug=category_slug, category__is_active=True)
    if request.GET.get("new") == "1":
        items = items.filter(is_new_arrival=True)
    if sort == "name":
        items = items.order_by("name")
    else:
        sort = "newest"
        items = items.order_by("-created_at")
    page_obj = Paginator(items, 24).get_page(request.GET.get("page"))
    return render(request, "products.html", {
        "seo_title": "Shop Toys and Gifts in Ponnur | BBC ENTERPRISES",
        "seo_description": (
            "Explore toys, gifts and novelty finds at BBC ENTERPRISES in Ponnur. "
            "Browse our latest collection."
        ),
        "page_obj": page_obj,
        "categories": Category.objects.filter(is_active=True),
        "selected_category": category_slug,
        "query": query,
        "sort": sort,
    })


@ensure_csrf_cookie
def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related("category").prefetch_related("images"),
        slug=slug, status=Product.Status.ACTIVE,
    )
    related = Product.objects.filter(
        status=Product.Status.ACTIVE, category=product.category
    ).exclude(pk=product.pk).select_related("category")[:4]
    return render(request, "product_detail.html", {
        "product": product,
        "related_products": related,
        "seo_title": f"{product.name} | BBC ENTERPRISES",
        "seo_description": product.description or (
            f"Discover {product.name} at BBC ENTERPRISES in Ponnur, Andhra Pradesh."
        ),
    })


@ensure_csrf_cookie
def cart(request):
    return render(request, "cart.html", {
        "seo_title": "Your Bag | BBC ENTERPRISES",
        "seo_description": "Review your selected finds before sending an order request to BBC ENTERPRISES.",
    })


def robots_txt(request):
    sitemap_url = f"{settings.SITE_URL}/sitemap.xml"
    return HttpResponse(
        f"User-agent: *\nDisallow: /owner/\nDisallow: /cart/\nSitemap: {sitemap_url}\n",
        content_type="text/plain",
    )


@require_POST
def validate_cart(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON request."}, status=400)
    if not isinstance(payload, list) or len(payload) > 50:
        return JsonResponse({"error": "Cart must contain no more than 50 items."}, status=400)
    ids, quantities = [], {}
    for row in payload:
        if not isinstance(row, dict):
            return JsonResponse({"error": "Each cart item must be an object."}, status=400)
        try:
            raw_id, raw_quantity = row.get("id"), row.get("qty")
            if isinstance(raw_id, bool) or isinstance(raw_quantity, bool):
                raise ValueError
            product_id, quantity = int(raw_id), int(raw_quantity)
            if (isinstance(raw_id, float) and raw_id != product_id) or (
                isinstance(raw_quantity, float) and raw_quantity != quantity
            ):
                raise ValueError
        except (TypeError, ValueError):
            return JsonResponse({"error": "Cart item IDs and quantities must be whole numbers."}, status=400)
        if product_id < 1 or quantity < 1 or quantity > 999:
            return JsonResponse({"error": "Cart quantities must be between 1 and 999."}, status=400)
        if product_id not in quantities:
            ids.append(product_id)
            quantities[product_id] = 0
        quantities[product_id] += quantity
    products_by_id = {
        item.pk: item for item in Product.objects.filter(
            pk__in=ids, status=Product.Status.ACTIVE
        ).select_related("category")
    }
    lines = []
    for product_id in ids:
        product = products_by_id.get(product_id)
        if product is None:
            lines.append({
                "id": product_id, "name": "Unavailable product", "image": "",
                "stock": 0, "available": False, "qty": 0,
            })
            continue
        stock = product.stock_quantity
        requested = quantities[product_id]
        quantity = min(requested, stock)
        available = stock > 0
        lines.append({
            "id": product.pk, "name": product.name, "stock": stock,
            "available": available, "qty": quantity,
            "image": product.main_image.url if product.main_image else "",
        })
    return JsonResponse({"items": lines})


def page_not_found(request, exception):
    return render(request, "404.html", {
        "seo_title": "Page Not Found | BBC ENTERPRISES",
        "seo_description": "The page you are looking for could not be found. Visit BBC ENTERPRISES to browse toys and gifts.",
    }, status=404)
