from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.shortcuts import render
from django.views import View

from accounts.models import CustomUser
from dashboard.features.member_dashboard.models import MemberTank


class DashboardDispatchView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        user = request.user
        if user.is_administrator():
            return redirect("admin_dashboard")
        if user.is_operator():
            return redirect("operator_dashboard")
        if user.is_member():
            tank, _ = MemberTank.objects.get_or_create(user=user)
            if not tank.setup_complete:
                return redirect("profile")
            return redirect("member_dashboard")
        messages.error(request, "Your account does not have a valid dashboard role.")
        return HttpResponseForbidden("Access denied.")


def page_not_found(request, exception):
    return render(request, "404.html", status=404)


def server_error(request):
    return render(request, "500.html", status=500)
