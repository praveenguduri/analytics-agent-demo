"""Stable governed identifiers shared across runtime modules."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GovernedIdentifiers:
    namespace: str = "https://example.com/northwind/"
    net_revenue: str = f"{namespace}NetRevenue"
    category: str = f"{namespace}Category"
    customer: str = f"{namespace}Customer"
    customer_country: str = f"{namespace}CustomerCountry"
    product: str = f"{namespace}Product"
    best_customer: str = f"{namespace}BestCustomer"
    declining_customer_engagement: str = (
        f"{namespace}DecliningCustomerEngagement"
    )
    product_restock_risk: str = f"{namespace}ProductRestockRisk"


IDENTIFIERS = GovernedIdentifiers()


def constants() -> GovernedIdentifiers:
    """Return immutable governed identifiers for compatibility callers."""

    return IDENTIFIERS
