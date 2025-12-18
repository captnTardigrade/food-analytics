"""
Zomato Receipt Data Extractor
=============================
Extracts structured data from Zomato food order PDF receipts.

Usage:
    from zomato_receipt_extractor import extract_receipt_data

    # Extract from a single file
    data = extract_receipt_data("Order_ID_7479836567.pdf")

    # Or process multiple files
    results = process_multiple_receipts(["receipt1.pdf", "receipt2.pdf"])
"""

import pdfplumber
import re

from data_schema import OrderItem, ReceiptData

from typing import List, Optional
from pathlib import Path

from tqdm import tqdm


def clean_price(price_str: str) -> float:
    """Extract numeric value from price string (handles ₹ symbol)."""
    if not price_str:
        return 0.0
    # Remove currency symbols, commas, and whitespace
    cleaned = re.sub(r"[₹,\s]", "", str(price_str))
    # Handle parentheses for negative values (discounts)
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def extract_field(text: str, pattern: str, group: int = 1) -> Optional[str]:
    """Extract a field using regex pattern."""
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return match.group(group).strip() if match else None


def extract_multiline_field(
    text: str, start_pattern: str, end_pattern: str
) -> Optional[str]:
    """Extract a field that may span multiple lines."""
    match = re.search(
        f"{start_pattern}(.*?){end_pattern}", text, re.IGNORECASE | re.DOTALL
    )
    if match:
        # Clean up whitespace while preserving meaningful content
        content = match.group(1).strip()
        # Replace multiple spaces/newlines with single space, but keep commas
        content = re.sub(r"[\n\r]+", ", ", content)
        content = re.sub(r"\s{2,}", " ", content)
        content = re.sub(r",\s*,", ",", content)  # Remove double commas
        return content.strip(", ")
    return None


def extract_zomato_address(text: str, label: str) -> Optional[str]:
    """
    Extract address from Zomato receipt format where address spans multiple lines
    and the label appears in the middle of the address.

    Zomato format example:
        MSH 11, Room 1103, First Floor, MSH 11, I I M, Vastrapur,
        Delivery Address: Ahmedabad, Gujarat, India, India
    """
    lines = text.split("\n")
    label_lower = label.lower()

    for i, line in enumerate(lines):
        if label_lower in line.lower():
            # Extract parts from the line containing the label
            parts = []

            # Check if there's content before this line (address start)
            if i > 0:
                prev_line = lines[i - 1].strip()
                # Check if prev line looks like an address (contains comma, or location words)
                if "," in prev_line or any(
                    word in prev_line.lower()
                    for word in ["floor", "room", "block", "sector", "road", "street"]
                ):
                    parts.append(prev_line)

            # Extract content after the label on the same line
            if ":" in line:
                after_colon = line.split(":", 1)[1].strip()
                if after_colon:
                    parts.append(after_colon)

            if parts:
                address = ", ".join(parts)
                # Clean up double commas
                address = re.sub(r",\s*,", ",", address)
                return address.strip(", ")

    return None


def extract_items_from_text(text: str) -> List[OrderItem]:
    """Extract order items from the receipt text."""

    item_pattern = re.compile(r"^(.*?)\s+(\d+)\s+₹?([\d,.]+)\s+₹?([\d,.]+)")

    # 3. Define keywords that signal we should STOP merging lines (Footers/Other charges)
    stop_keywords = [
        "Total",
        "Taxes",
        "Delivery",
        "Restaurant",
        "Platform",
        "Terms",
        "Order",
        "Zomato",
        "3-month",
    ]

    extracted_items = []
    current_item = None
    lines = text.split("\n")

    for line in lines:
        line = line.strip()
        if not line or "Item Quantity" in line:
            continue

        # Attempt to match the "New Item" pattern
        match = item_pattern.search(line)

        if match:
            # If we were building a previous item, save it now
            if current_item:
                extracted_items.append(current_item)

            # Create the new item
            name, qty, unit, total = match.groups()
            current_item = OrderItem(
                name=name.strip(),
                quantity=int(qty),
                unit_price=float(unit.replace(",", "")),
                total_price=float(total.replace(",", "")),
            )

        elif current_item:
            # No match? It might be a continuation of the name OR a footer.

            # Check if line starts with a "Stop Keyword"
            is_footer = any(line.lower().startswith(k.lower()) for k in stop_keywords)

            if not is_footer:
                # It's part of the name! Append it.
                current_item.name += " " + line
            else:
                # It's a footer/other charge. Save the current item and reset.
                extracted_items.append(current_item)
                current_item = None

    # Capture the very last item if loop finishes
    if current_item:
        extracted_items.append(current_item)

    return extracted_items


def extract_items_from_table(pdf_path: str) -> List[OrderItem]:
    """Extract order items using table extraction."""
    items = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                if not table:
                    continue

                # Look for tables with Item/Quantity/Price headers
                header_row = None
                for i, row in enumerate(table):
                    if row and any("item" in str(cell).lower() for cell in row if cell):
                        header_row = i
                        break

                if header_row is not None:
                    # Process rows after header
                    for row in table[header_row + 1 :]:
                        if row and len(row) >= 4:
                            name = row[0]
                            # Skip empty or header-like rows
                            if not name or name.lower() in ["item", ""]:
                                continue
                            # Skip rows that are clearly not items
                            if any(
                                x in str(name).lower()
                                for x in [
                                    "taxes",
                                    "delivery",
                                    "platform",
                                    "total",
                                    "subtotal",
                                ]
                            ):
                                continue

                            try:
                                items.append(
                                    OrderItem(
                                        name=str(name).strip(),
                                        quantity=int(row[1]) if row[1] else 1,
                                        unit_price=clean_price(row[2]),
                                        total_price=clean_price(row[3]),
                                    )
                                )
                            except (ValueError, IndexError):
                                continue

    return items


def extract_receipt_data(pdf_path: str) -> ReceiptData:
    """
    Extract all data from a Zomato receipt PDF.

    Args:
        pdf_path: Path to the PDF file

    Returns:
        ReceiptData object with all extracted information
    """
    pdf_path = Path(pdf_path)

    # Extract full text
    with pdfplumber.open(pdf_path) as pdf:
        full_text = ""
        for page in pdf.pages:
            full_text += page.extract_text() or ""

    # Extract basic fields
    order_id = extract_field(full_text, r"Order ID[:\s]+(\d+)")
    order_time = extract_field(full_text, r"Order Time[:\s]+(.+?)(?:\n|Customer)")
    customer_name = extract_field(full_text, r"Customer Name[:\s]+(.+?)(?:\n|Delivery)")

    # Delivery address - Zomato specific format
    delivery_address = extract_zomato_address(full_text, "Delivery Address")

    # Restaurant details
    restaurant_name = extract_field(
        full_text, r"Restaurant Name[:\s]+(.+?)(?:\n|Restaurant Address)"
    )

    # Restaurant address - Zomato specific format
    restaurant_address = extract_zomato_address(full_text, "Restaurant Address")

    # Delivery partner
    delivery_partner = extract_field(
        full_text, r"Delivery partner'?s? Name[:\s]+(.+?)(?:\n|Item)"
    )

    # FSSAI License
    fssai = extract_field(full_text, r"Lic\. No\.\s*(\d+)")

    # Extract items (try both methods)
    items = extract_items_from_text(full_text)

    # Calculate subtotal from items
    subtotal = sum(item.total_price for item in items)

    # Extract pricing components
    taxes = clean_price(extract_field(full_text, r"Taxes\s*₹?([\d,.]+)") or "0")

    delivery_charge = clean_price(
        extract_field(full_text, r"Delivery charge[s]?\s*(?:subtotal)?\s*₹?([\d,.]+)")
        or "0"
    )

    platform_fee = clean_price(
        extract_field(full_text, r"Platform fee\s*₹?([\d,.]+)") or "0"
    )

    # Discounts (look for Gold, promo, or other discount lines)
    discounts = 0.0
    discount_patterns = [
        r"Free Delivery with Gold\s*\(₹?([\d,.]+)\)",
        r"Discount\s*[-–]?\s*₹?([\d,.]+)",
        r"(Restaurant)?Promo\s*[-–]?\s*₹?([\d,.]+)",
        r"Coupon\s*[-–]?\s*₹?([\d,.]+)",
    ]
    for pattern in discount_patterns:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            discounts += clean_price(match.group(1))

    packaging_charge = 0.0
    packaging_charge_patterns = [r"Restaurant Packaging Charges\s*₹?([\d,.]+)"]
    for pattern in packaging_charge_patterns:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            packaging_charge = clean_price(match.group(1))

    # Total - look for the final "Total" line (usually the last one with the highest value)
    total_matches = re.findall(
        r"(?:^|\s)Total\s*₹?([\d,.]+)", full_text, re.IGNORECASE | re.MULTILINE
    )
    if total_matches:
        # Get the last total value (which is typically the final order total)
        total = clean_price(total_matches[-1])
    else:
        total = 0.0

    return ReceiptData(
        order_id=order_id or "Unknown",
        order_time=order_time or "Unknown",
        customer_name=customer_name or "Unknown",
        delivery_address=delivery_address or "Unknown",
        restaurant_name=restaurant_name or "Unknown",
        restaurant_address=restaurant_address or "Unknown",
        restaurant_fssai=fssai,
        delivery_partner=delivery_partner or "Unknown",
        items=items,
        subtotal=subtotal,
        taxes=taxes,
        delivery_charge=delivery_charge,
        packaging_charge=packaging_charge,
        platform_fee=platform_fee,
        discounts=discounts,
        total=total,
        source_file=pdf_path.name,
    )


def process_multiple_receipts(pdf_paths: List[str]) -> List[ReceiptData]:
    """Process multiple receipt PDFs."""
    results = []
    for path in tqdm(pdf_paths):
        try:
            data = extract_receipt_data(path)
            results.append(data)
        except Exception as e:
            print(f"Error processing {path}: {e}")
    return results


def receipts_to_dataframe(receipts: List[ReceiptData]):
    """Convert list of receipts to a pandas DataFrame."""
    import pandas as pd

    rows = []
    for receipt in receipts:
        base_data = {
            "order_id": receipt.order_id,
            "order_time": receipt.order_time,
            "customer_name": receipt.customer_name,
            "delivery_address": receipt.delivery_address,
            "restaurant_name": receipt.restaurant_name,
            "restaurant_address": receipt.restaurant_address,
            "delivery_partner": receipt.delivery_partner,
            "num_items": len(receipt.items),
            "item_names": "--- ".join(item.name for item in receipt.items),
            "subtotal": receipt.subtotal,
            "taxes": receipt.taxes,
            "delivery_charge": receipt.delivery_charge,
            "packaging_charge": receipt.packaging_charge,
            "platform_fee": receipt.platform_fee,
            "discounts": receipt.discounts,
            "total": receipt.total,
            "source_file": receipt.source_file,
        }
        rows.append(base_data)

    return pd.DataFrame(rows)


# Demo function
def demo_extraction(pdf_path: str):
    """Run a demo extraction and print results."""
    print(f"Extracting data from: {pdf_path}")
    print("=" * 60)

    data = extract_receipt_data(pdf_path)

    print(f"\n📋 ORDER DETAILS")
    print(f"   Order ID: {data.order_id}")
    print(f"   Order Time: {data.order_time}")

    print(f"\n👤 CUSTOMER")
    print(f"   Name: {data.customer_name}")
    print(f"   Address: {data.delivery_address}")

    print(f"\n🍽️  RESTAURANT")
    print(f"   Name: {data.restaurant_name}")
    print(f"   Address: {data.restaurant_address}")
    print(f"   FSSAI: {data.restaurant_fssai}")

    print(f"\n🚴 DELIVERY")
    print(f"   Partner: {data.delivery_partner}")

    print(f"\n🛒 ITEMS")
    for item in data.items:
        print(f"   • {item.name}")
        print(f"     Qty: {item.quantity} × ₹{item.unit_price} = ₹{item.total_price}")

    print(f"\n💰 PRICING")
    print(f"   Subtotal:        ₹{data.subtotal:.2f}")
    print(f"   Taxes:           ₹{data.taxes:.2f}")
    print(f"   Delivery:        ₹{data.delivery_charge:.2f}")
    print(f"   Platform Fee:    ₹{data.platform_fee:.2f}")
    print(f"   Discounts:      -₹{data.discounts:.2f}")
    print(f"   ─────────────────────")
    print(f"   TOTAL:           ₹{data.total:.2f}")

    print(f"\n📄 JSON OUTPUT")
    print(data.to_json())

    return data


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        pdf_file = sys.argv[1]
    else:
        # Default test file
        pdf_file = "./zomato/Order_ID_7590382189.pdf"

    demo_extraction(pdf_file)
