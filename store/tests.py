import io
import json
import tempfile
from pathlib import Path
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .forms import ProductForm
from .models import Category, InventoryLog, Product, validate_product_image


class StorefrontTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        self.media_settings = override_settings(MEDIA_ROOT=self.media_dir.name)
        self.media_settings.enable()
        self.addCleanup(self.media_settings.disable)
        self.category = Category.objects.create(name="Test category")
        self.product = self.make_product("Test toy", "TEST-001", 4)

    def image_upload(self):
        output = io.BytesIO()
        Image.new("RGB", (16, 16), "#ff7a1a").save(output, format="PNG")
        from django.core.files.uploadedfile import SimpleUploadedFile
        return SimpleUploadedFile("test.png", output.getvalue(), content_type="image/png")

    def make_product(self, name, sku, stock):
        return Product.objects.create(
            name=name, sku=sku, category=self.category, description="Test product",
            stock_quantity=stock, main_image=self.image_upload(),
            status=Product.Status.ACTIVE,
        )

    def test_cart_validation_returns_only_server_product_data_and_clamps_stock(self):
        response = self.client.post(
            reverse("store:validate_cart"),
            data=json.dumps([{"id": self.product.pk, "qty": 8}]),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        line = result["items"][0]
        self.assertEqual(set(result), {"items"})
        self.assertEqual(set(line), {"id", "name", "image", "stock", "available", "qty"})
        self.assertEqual(line["id"], self.product.pk)
        self.assertEqual(line["name"], self.product.name)
        self.assertEqual(line["qty"], 4)
        self.assertEqual(line["stock"], 4)
        self.assertTrue(line["available"])

    def test_cart_validation_marks_out_of_stock_products_unavailable(self):
        unavailable = self.make_product("Test empty toy", "TEST-002", 0)
        response = self.client.post(
            reverse("store:validate_cart"),
            data=json.dumps([{"id": unavailable.pk, "qty": 1}]),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        line = response.json()["items"][0]
        self.assertFalse(line["available"])
        self.assertEqual(line["qty"], 0)
        self.assertEqual(line["stock"], 0)

    def test_cart_validation_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(
            reverse("store:validate_cart"),
            data=json.dumps([{"id": self.product.pk, "qty": 1}]),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_owner_pages_redirect_anonymous_visitors_to_sign_in(self):
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))
        root_response = self.client.get(reverse("accounts:owner_home"))
        self.assertEqual(root_response.status_code, 302)
        self.assertTrue(root_response["Location"].startswith(reverse("accounts:login")))
        self.assertEqual(self.client.get(reverse("accounts:products")).status_code, 302)

    def test_public_and_staff_pages_render(self):
        public_urls = [
            reverse("store:home"),
            reverse("store:products"),
            reverse("store:product_detail", args=[self.product.slug]),
            reverse("store:cart"),
        ]
        for url in public_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

        staff = get_user_model().objects.create_user(
            username="page-owner", password="not-a-real-password", is_staff=True
        )
        self.client.force_login(staff)
        owner_urls = [
            reverse("accounts:owner_home"),
            reverse("accounts:dashboard"),
            reverse("accounts:products"),
            reverse("accounts:product_add"),
            reverse("accounts:product_edit", args=[self.product.pk]),
            reverse("accounts:product_delete", args=[self.product.pk]),
            reverse("accounts:categories"),
            reverse("accounts:category_edit", args=[self.category.pk]),
        ]
        for url in owner_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                if url in (
                    reverse("accounts:product_add"),
                    reverse("accounts:products"),
                    reverse("accounts:dashboard"),
                ):
                    self.assertNotContains(response, "selling_price")
                    self.assertNotContains(response, "₹")
        self.assertNotIn("selling_price", ProductForm().fields)
        self.assertNotIn("original_price", ProductForm().fields)

    def test_seo_metadata_crawl_endpoints_and_noindex(self):
        home = self.client.get(reverse("store:home"))
        self.assertContains(home, "<title>BBC ENTERPRISES | Toys and Gifts in Ponnur</title>")
        self.assertContains(
            home,
            '<meta name="description" content="Discover toys, gifts and delightful finds at BBC ENTERPRISES on SPP Road in Ponnur, Andhra Pradesh.">',
        )
        self.assertContains(
            home,
            '<link rel="canonical" href="http://localhost:8000/">',
        )
        self.assertContains(home, 'property="og:title"')
        self.assertContains(home, 'name="twitter:card" content="summary"')
        self.assertContains(home, '"@type":"LocalBusiness"')
        self.assertContains(home, '"name":"BBC ENTERPRISES"')
        self.assertContains(home, '"telephone":"+91 9701990273"')
        self.assertContains(home, '"hasMap":"https://maps.app.goo.gl/u6vUTzJy8neYW3A18"')

        cart = self.client.get(reverse("store:cart"))
        self.assertContains(cart, '<meta name="robots" content="noindex, nofollow">')

        robots = self.client.get(reverse("store:robots_txt"))
        self.assertEqual(robots["Content-Type"], "text/plain")
        self.assertContains(robots, "Disallow: /owner/")
        self.assertContains(robots, "Disallow: /cart/")
        self.assertContains(robots, "Sitemap: http://localhost:8000/sitemap.xml")

        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        self.assertContains(sitemap, f"/products/{self.product.slug}/")

        staff = get_user_model().objects.create_user(
            username="seo-owner", password="not-a-real-password", is_staff=True
        )
        self.client.force_login(staff)
        owner_page = self.client.get(reverse("accounts:dashboard"))
        self.assertContains(owner_page, '<meta name="robots" content="noindex, nofollow">')

    def test_all_owner_routes_other_than_login_redirect_anonymous_visitors(self):
        image_id = 1
        requests = [
            ("GET", reverse("accounts:owner_home")),
            ("GET", reverse("accounts:dashboard")),
            ("GET", reverse("accounts:products")),
            ("GET", reverse("accounts:product_add")),
            ("GET", reverse("accounts:product_edit", args=[self.product.pk])),
            ("GET", reverse("accounts:product_delete", args=[self.product.pk])),
            ("POST", reverse("accounts:product_delete", args=[self.product.pk])),
            ("POST", reverse("accounts:product_stock", args=[self.product.pk])),
            ("POST", reverse("accounts:product_image_delete", args=[self.product.pk, image_id])),
            ("GET", reverse("accounts:categories")),
            ("POST", reverse("accounts:categories")),
            ("GET", reverse("accounts:category_edit", args=[self.category.pk])),
            ("GET", reverse("accounts:logout")),
            ("POST", reverse("accounts:logout")),
        ]
        for method, url in requests:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method.lower())(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response["Location"].startswith(reverse("accounts:login")))
        self.assertEqual(self.client.get(reverse("accounts:login")).status_code, 200)

    def test_quick_stock_change_writes_inventory_log_with_staff_user(self):
        staff = get_user_model().objects.create_user(
            username="shop-owner", password="not-a-real-password", is_staff=True
        )
        self.client.force_login(staff)
        response = self.client.post(
            reverse("accounts:product_stock", args=[self.product.pk]),
            {"stock_quantity": 9},
        )
        self.assertEqual(response.status_code, 302)
        self.product.refresh_from_db()
        log = InventoryLog.objects.get(product=self.product)
        self.assertEqual(self.product.stock_quantity, 9)
        self.assertEqual(log.quantity_change, 5)
        self.assertEqual(log.changed_by, staff)

    def test_main_image_upload_is_converted_to_webp(self):
        self.assertTrue(self.product.main_image.name.lower().endswith(".webp"))
        with Image.open(self.product.main_image.path) as stored:
            self.assertEqual(stored.format, "WEBP")

    def test_image_upload_rejects_files_over_five_megabytes_and_unsupported_types(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        too_large = SimpleUploadedFile("large.png", b"x" * (5 * 1024 * 1024 + 1))
        with self.assertRaises(ValidationError):
            validate_product_image(too_large)

        gif_buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "red").save(gif_buffer, format="GIF")
        unsupported = SimpleUploadedFile("animated.gif", gif_buffer.getvalue(), content_type="image/gif")
        with self.assertRaises(ValidationError):
            validate_product_image(unsupported)

    def test_out_of_stock_detail_does_not_render_add_or_order_controls(self):
        unavailable = self.make_product("Test empty toy", "TEST-003", 0)
        response = self.client.get(reverse("store:product_detail", args=[unavailable.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, f'data-product-id="{unavailable.pk}"')
        self.assertNotContains(response, "data-open-order")

    def test_customer_pages_hide_price_and_offer_copy_and_show_order_panel(self):
        for url in (
            reverse("store:home"),
            reverse("store:products"),
            reverse("store:product_detail", args=[self.product.slug]),
            reverse("store:cart"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "₹")
                self.assertNotContains(response, "% off")
                self.assertNotContains(response, "Special offers")
                self.assertContains(response, "Order on WhatsApp")
        home = self.client.get(reverse("store:home"))
        self.assertContains(home, "Visit Our Store")
        self.assertContains(home, "Get Directions")
        self.assertContains(
            home,
            "https://www.google.com/maps/dir/?api=1&amp;destination=16.06682106622648%2C80.55006465917303",
        )
        self.assertContains(home, '"hasMap":"https://maps.app.goo.gl/u6vUTzJy8neYW3A18"')
        self.assertContains(home, 'class="location-map"')
        self.assertContains(home, "16.06682106622648%2C80.55006465917303")
        self.assertContains(home, "+91 9701990273")
        self.assertContains(home, "No. 15, 2-1/112, SPP Rd, Ponnur, Andhra Pradesh 522124")
        self.assertContains(home, "Location")

    def test_product_listing_supports_name_sort(self):
        self.make_product("Alpha toy", "TEST-ALPHA", 2)
        self.make_product("Zulu toy", "TEST-ZULU", 2)
        response = self.client.get(reverse("store:products"), {"sort": "name"})
        self.assertEqual(response.status_code, 200)
        names = [product.name for product in response.context["page_obj"].object_list]
        self.assertEqual(names, ["Alpha toy", "Test toy", "Zulu toy"])
        self.assertContains(response, "Name A–Z")
        self.assertNotContains(response, "Price:")

    def test_shop_photo_import_is_ordered_named_and_idempotent(self):
        base_dir = Path(self.media_dir.name) / "import-source"
        shop_dir = base_dir / "static" / "images" / "shop"
        shop_dir.mkdir(parents=True)
        for filename in ("unnamed.webp", "unnamed (1).webp"):
            Image.new("RGB", (16, 16), "#ff7a1a").save(shop_dir / filename, format="WEBP")
        (base_dir / "shop_names.txt").write_text(
            "First Shop Toy\nSecond Shop Toy\n",
            encoding="utf-8",
        )

        with override_settings(BASE_DIR=base_dir):
            output = StringIO()
            call_command("import_shop_photos", stdout=output)
            call_command("import_shop_photos", stdout=output)

        imported = Product.objects.filter(sku__startswith="BBC-").order_by("sku")
        self.assertEqual(imported.count(), 2)
        self.assertEqual(
            list(imported.values_list("name", flat=True)),
            ["First Shop Toy", "Second Shop Toy"],
        )
        self.assertTrue(all(item.status == Product.Status.ACTIVE for item in imported))
        self.assertTrue(all(item.is_new_arrival and item.stock_quantity == 10 for item in imported))
        self.assertTrue(all(item.selling_price is None for item in imported))
        self.assertEqual(output.getvalue().count("2 created, 0 already imported"), 1)
        self.assertEqual(output.getvalue().count("0 created, 2 already imported"), 1)
