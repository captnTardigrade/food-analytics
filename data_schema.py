import json
from dataclasses import dataclass, asdict
from typing import List, Optional, Dict, Any

@dataclass
class OrderItem:
    """Represents a single item in the order."""

    name: str
    quantity: int
    unit_price: float
    total_price: float


@dataclass
class ReceiptData:
    """Structured data from a Zomato receipt."""

    # Order details
    order_id: str
    order_time: str

    # Customer details
    customer_name: str
    delivery_address: str

    # Restaurant details
    restaurant_name: str
    restaurant_address: str
    restaurant_fssai: Optional[str]

    # Delivery details
    delivery_partner: Optional[str]

    # Items
    items: List[OrderItem]

    # Pricing breakdown
    subtotal: float
    taxes: float
    delivery_charge: float
    packaging_charge: float
    platform_fee: float
    discounts: float
    total: float

    # Metadata
    source_file: str

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        data = asdict(self)
        data["items"] = [asdict(item) for item in self.items]
        return data

    def to_json(self, indent: int = 2) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

