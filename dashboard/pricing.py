from decimal import Decimal

from dashboard.features.member_dashboard.models import LPGSupplyRequest


DELIVERY_FEE = Decimal("0.00")


def estimate_order_price(request_type, product):
    price_field = {
        LPGSupplyRequest.RequestType.REFILL: "refill_price",
        LPGSupplyRequest.RequestType.REPLACEMENT: "replacement_price",
    }.get(request_type)
    if price_field is None:
        raise ValueError(f"Unsupported LPG request type: {request_type}")
    return getattr(product, price_field) + DELIVERY_FEE
