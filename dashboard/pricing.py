from decimal import Decimal

from dashboard.models import LPGSupplyRequest, MemberTank


DELIVERY_FEE = Decimal("0.00")

ORDER_PRICE_ESTIMATES = {
    LPGSupplyRequest.RequestType.REFILL: {
        MemberTank.LPGBrand.PETRON_GASUL: {
            MemberTank.TankSize.SMALL: Decimal("1000.00"),
            MemberTank.TankSize.MEDIUM: Decimal("2000.00"),
            MemberTank.TankSize.LARGE: Decimal("3500.00"),
        },
        MemberTank.LPGBrand.SOLANE: {
            MemberTank.TankSize.SMALL: Decimal("1020.00"),
            MemberTank.TankSize.MEDIUM: Decimal("2050.00"),
            MemberTank.TankSize.LARGE: Decimal("3600.00"),
        },
        MemberTank.LPGBrand.PRYCE_GAS: {
            MemberTank.TankSize.SMALL: Decimal("980.00"),
            MemberTank.TankSize.MEDIUM: Decimal("1950.00"),
            MemberTank.TankSize.LARGE: Decimal("3400.00"),
        },
        MemberTank.LPGBrand.PHOENIX_SUPER_LPG: {
            MemberTank.TankSize.SMALL: Decimal("990.00"),
            MemberTank.TankSize.MEDIUM: Decimal("1980.00"),
            MemberTank.TankSize.LARGE: Decimal("3450.00"),
        },
        MemberTank.LPGBrand.REGASCO: {
            MemberTank.TankSize.SMALL: Decimal("970.00"),
            MemberTank.TankSize.MEDIUM: Decimal("1900.00"),
            MemberTank.TankSize.LARGE: Decimal("3350.00"),
        },
    },
    LPGSupplyRequest.RequestType.REPLACEMENT: {
        MemberTank.LPGBrand.PETRON_GASUL: {
            MemberTank.TankSize.SMALL: Decimal("1500.00"),
            MemberTank.TankSize.MEDIUM: Decimal("2500.00"),
            MemberTank.TankSize.LARGE: Decimal("4000.00"),
        },
        MemberTank.LPGBrand.SOLANE: {
            MemberTank.TankSize.SMALL: Decimal("1520.00"),
            MemberTank.TankSize.MEDIUM: Decimal("2550.00"),
            MemberTank.TankSize.LARGE: Decimal("4100.00"),
        },
        MemberTank.LPGBrand.PRYCE_GAS: {
            MemberTank.TankSize.SMALL: Decimal("1480.00"),
            MemberTank.TankSize.MEDIUM: Decimal("2450.00"),
            MemberTank.TankSize.LARGE: Decimal("3900.00"),
        },
        MemberTank.LPGBrand.PHOENIX_SUPER_LPG: {
            MemberTank.TankSize.SMALL: Decimal("1490.00"),
            MemberTank.TankSize.MEDIUM: Decimal("2480.00"),
            MemberTank.TankSize.LARGE: Decimal("3950.00"),
        },
        MemberTank.LPGBrand.REGASCO: {
            MemberTank.TankSize.SMALL: Decimal("1470.00"),
            MemberTank.TankSize.MEDIUM: Decimal("2400.00"),
            MemberTank.TankSize.LARGE: Decimal("3850.00"),
        },
    },
}


def estimate_order_price(request_type, lpg_brand, tank_size):
    return ORDER_PRICE_ESTIMATES[request_type][lpg_brand][tank_size] + DELIVERY_FEE
