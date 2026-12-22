from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect


def owner_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active or not request.user.is_staff:
            if request.user.is_authenticated:
                messages.error(request, "This area is for authorized shop staff.")
                return redirect("accounts:login")
            return redirect(f"/owner/login/?next={request.path}")
        return view_func(request, *args, **kwargs)
    return wrapped
