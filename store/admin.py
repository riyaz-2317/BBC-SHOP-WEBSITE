from django.contrib import admin

# Register your models here.
from django.contrib import admin

from .models import Category, InventoryLog, Product, ProductImage


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "sku", "category", "stock_quantity", "status")
    list_filter = ("status", "category", "is_featured", "is_new_arrival")
    search_fields = ("name", "sku")
    exclude = ("selling_price", "original_price")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ProductImageInline]

    def save_model(self, request, obj, form, change):
        old_stock = None
        if change:
            old_stock = Product.objects.only("stock_quantity").get(pk=obj.pk).stock_quantity
        super().save_model(request, obj, form, change)
        if old_stock is None or old_stock != obj.stock_quantity:
            InventoryLog.objects.create(
                product=obj,
                quantity_change=obj.stock_quantity if old_stock is None else obj.stock_quantity - old_stock,
                reason="Initial stock" if old_stock is None else "Stock updated in admin",
                changed_by=request.user,
            )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(InventoryLog)
class InventoryLogAdmin(admin.ModelAdmin):
    list_display = ("product", "quantity_change", "reason", "changed_by", "created_at")
    list_filter = ("created_at",)
    search_fields = ("product__name", "reason", "changed_by__username")
    readonly_fields = ("product", "quantity_change", "reason", "changed_by", "created_at")
