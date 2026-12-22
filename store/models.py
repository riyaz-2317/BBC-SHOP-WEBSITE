import io
import os
import uuid

from PIL import Image, UnidentifiedImageError
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import models
from django.utils.text import slugify


ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024


def validate_product_image(image):
    if image.size > MAX_IMAGE_SIZE:
        raise ValidationError("Image files must be 5 MB or smaller.")
    try:
        image.seek(0)
        with Image.open(image) as opened:
            if opened.format not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError("Upload a JPG, PNG, or WebP image.")
            opened.verify()
        image.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError("Upload a valid JPG, PNG, or WebP image.")


def unique_slug(instance, value):
    base = slugify(value) or "item"
    candidate = base
    index = 2
    model = type(instance)
    while model.objects.filter(slug=candidate).exclude(pk=instance.pk).exists():
        candidate = f"{base}-{index}"
        index += 1
    return candidate


class Category(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="categories/", blank=True, validators=[validate_product_image])
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        if self.image and not getattr(self.image, "_committed", True):
            validate_product_image(self.image)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    sku = models.CharField(max_length=80, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    description = models.TextField(blank=True)
    brand = models.CharField(max_length=120, blank=True)
    options = models.CharField(max_length=255, blank=True, help_text="Available colours, sizes, or other options.")
    selling_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    original_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    stock_quantity = models.PositiveIntegerField(default=0)
    main_image = models.ImageField(upload_to="products/%Y/%m/", validators=[validate_product_image])
    is_featured = models.BooleanField(default=False)
    is_new_arrival = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="product_status_created_idx"),
            models.Index(fields=["category"], name="product_category_idx"),
            models.Index(fields=["slug"], name="product_slug_idx"),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        if self.main_image and not getattr(self.main_image, "_committed", True):
            validate_product_image(self.main_image)
            try:
                self.main_image.seek(0)
                with Image.open(self.main_image) as source:
                    source.load()
                    if source.format not in ALLOWED_IMAGE_FORMATS:
                        raise ValidationError("Upload a JPG, PNG, or WebP image.")
                    source.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                    if source.mode not in ("RGB", "RGBA"):
                        source = source.convert("RGBA" if "A" in source.getbands() else "RGB")
                    output = io.BytesIO()
                    source.save(output, format="WEBP", quality=86, method=6)
                stem = os.path.splitext(os.path.basename(self.main_image.name))[0] or uuid.uuid4().hex
                self.main_image = ContentFile(output.getvalue(), name=f"{stem}.webp")
            except (UnidentifiedImageError, OSError, ValueError):
                raise ValidationError("Upload a valid JPG, PNG, or WebP image.")
        super().save(*args, **kwargs)

    @property
    def in_stock(self):
        return self.stock_quantity > 0

    @property
    def is_low_stock(self):
        return self.stock_quantity <= getattr(settings, "LOW_STOCK_THRESHOLD", 5)

    def __str__(self):
        return self.name


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/gallery/", validators=[validate_product_image])
    alt_text = models.CharField(max_length=180, blank=True)

    def save(self, *args, **kwargs):
        if self.image and not getattr(self.image, "_committed", True):
            validate_product_image(self.image)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.alt_text or f"Image for {self.product}"


class InventoryLog(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="inventory_logs")
    quantity_change = models.IntegerField()
    reason = models.CharField(max_length=180)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_changes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.product}: {self.quantity_change:+d} ({self.reason})"
