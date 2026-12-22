from django import forms

from .models import Category, Product


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name", "sku", "category", "description", "brand", "options",
            "stock_quantity", "main_image",
            "is_featured", "is_new_arrival", "status",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "options": forms.TextInput(attrs={"placeholder": "e.g. Red, blue / Small, medium"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.all()
        self.fields["main_image"].required = not bool(self.instance and self.instance.pk)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description", "image", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class QuickStockForm(forms.Form):
    stock_quantity = forms.IntegerField(min_value=0)
