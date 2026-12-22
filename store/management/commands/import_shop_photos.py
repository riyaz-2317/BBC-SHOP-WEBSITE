from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from store.models import Category, Product


class Command(BaseCommand):
    help = "Import the numbered shop photos as active toy products."

    def handle(self, *args, **options):
        image_dir = Path(settings.BASE_DIR) / "static" / "images" / "shop"
        ordered_paths = [(1, image_dir / "unnamed.webp")]
        ordered_paths.extend(
            (number + 1, image_dir / f"unnamed ({number}).webp")
            for number in range(1, 14)
        )
        ordered_paths = [(index, path) for index, path in ordered_paths if path.is_file()]
        if not ordered_paths:
            raise CommandError(f"No shop photos were found in {image_dir}.")

        names_path = Path(settings.BASE_DIR) / "shop_names.txt"
        names = names_path.read_text(encoding="utf-8-sig").splitlines() if names_path.is_file() else []

        category = Category.objects.filter(name="Toys").first()
        if category is None:
            category = Category.objects.create(name="Toys", is_active=True)
        elif not category.is_active:
            category.is_active = True
            category.save(update_fields=["is_active"])

        created = 0
        skipped = 0
        for index, image_path in ordered_paths:
            sku = f"BBC-{index:03d}"
            if Product.objects.filter(sku=sku).exists():
                skipped += 1
                continue

            name = names[index - 1].strip() if index <= len(names) else ""
            if not name:
                name = f"Toy Item {index}"
            with image_path.open("rb") as image_file:
                Product.objects.create(
                    name=name,
                    sku=sku,
                    category=category,
                    description="Available at BBC ENTERPRISES, Ponnur. Message us on WhatsApp for details.",
                    stock_quantity=10,
                    is_new_arrival=True,
                    status=Product.Status.ACTIVE,
                    main_image=File(image_file, name=image_path.name),
                )
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f"Shop photo import complete: {created} created, {skipped} already imported."
        ))
