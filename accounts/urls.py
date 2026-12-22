from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.dashboard, name="owner_home"),
    path("login/", views.owner_login, name="login"),
    path("logout/", views.owner_logout, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("products/", views.product_list, name="products"),
    path("products/add/", views.product_form, name="product_add"),
    path("products/<int:product_id>/edit/", views.product_form, name="product_edit"),
    path("products/<int:product_id>/delete/", views.product_delete, name="product_delete"),
    path("products/<int:product_id>/stock/", views.product_stock, name="product_stock"),
    path("products/<int:product_id>/images/<int:image_id>/delete/", views.product_image_delete, name="product_image_delete"),
    path("categories/", views.category_list, name="categories"),
    path("categories/<int:category_id>/edit/", views.category_edit, name="category_edit"),
]
