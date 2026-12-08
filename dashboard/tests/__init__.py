from dashboard.tests.admin_console import AdminConsoleFeatureTests
from dashboard.tests.admin_dashboard import AdminDashboardFeatureTests
from dashboard.tests.member_dashboard import MemberConsumptionTests
from dashboard.tests.refill_replacement import MemberSupplyRequestTests
from dashboard.tests.role_hardening import RoleDashboardHardeningTests

__all__ = [
    "AdminConsoleFeatureTests",
    "AdminDashboardFeatureTests",
    "MemberConsumptionTests",
    "MemberSupplyRequestTests",
    "RoleDashboardHardeningTests",
]
