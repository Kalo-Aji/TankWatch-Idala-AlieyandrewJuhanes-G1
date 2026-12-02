from dashboard.features.member_dashboard.tests import MemberConsumptionTests

__all__ = ["MemberConsumptionTests"]
from dashboard.features.admin_console.tests import AdminConsoleFeatureTests
from dashboard.features.admin_dashboard.tests import AdminDashboardFeatureTests
from dashboard.features.member_dashboard.tests import MemberConsumptionTests
from dashboard.features.operator_dashboard.tests import OperatorDashboardFeatureTests
from dashboard.tests.refill_replacement import MemberSupplyRequestTests

__all__ = [
    "AdminConsoleFeatureTests",
    "AdminDashboardFeatureTests",
    "MemberConsumptionTests",
    "MemberSupplyRequestTests",
    "OperatorDashboardFeatureTests",
]
