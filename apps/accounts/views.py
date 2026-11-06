from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.progress.services import get_dashboard_stats


@login_required
def profile(request):
    return render(
        request,
        "accounts/profile.html",
        {"stats": get_dashboard_stats(request.user)},
    )
