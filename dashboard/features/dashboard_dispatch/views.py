from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.views import View

from dashboard.features.member_dashboard.models import MemberTank


class DashboardDispatchView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        user = request.user
        if user.is_administrator():
            return redirect("admin_dashboard")
        if user.is_operator():
            return redirect("operator_dashboard")
        tank, _ = MemberTank.objects.get_or_create(user=user)
        if not tank.setup_complete:
            return redirect("profile")
        return redirect("member_dashboard")
