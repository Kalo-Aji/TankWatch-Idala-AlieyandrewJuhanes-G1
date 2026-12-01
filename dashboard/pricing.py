from decimal import Decimal

from dashboard.models import LPGSupplyRequest, MemberTank


DELIVERY_FEE = Decimal("0.00")

ORDER_PRICE_ESTIMATES = {
    LPGSupplyRequest.RequestType.REFILL: {
        MemberTank.TankSize.SMALL: Decimal("550.00"),
        MemberTank.TankSize.MEDIUM: Decimal("1700.00"),
        MemberTank.TankSize.LARGE: Decimal("3900.00"),
    },
    LPGSupplyRequest.RequestType.REPLACEMENT: {
        MemberTank.TankSize.SMALL: Decimal("1200.00"),
        MemberTank.TankSize.MEDIUM: Decimal("3000.00"),
        MemberTank.TankSize.LARGE: Decimal("6200.00"),
    },
}


def estimate_order_total(request_type, tank_size):
    return ORDER_PRICE_ESTIMATES[request_type][tank_size] + DELIVERY_FEE
