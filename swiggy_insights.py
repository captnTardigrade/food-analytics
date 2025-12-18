from bs4 import BeautifulSoup
from data_schema import ReceiptData, OrderItem
from typing import List
from tqdm import tqdm
import re

def clean_price(price_str: str) -> float:
    """Extracts numeric value from strings like '₹ 460.00' or '- ₹ 150.00'."""
    if not price_str:
        return 0.0
    # Remove currency symbol, commas, and whitespace
    clean = re.sub(r"[^\d.-]", "", price_str)
    try:
        return float(clean)
    except ValueError:
        return 0.0


def clean_text(text: str) -> str:
    """Cleans up whitespace and newlines."""
    if not text:
        return ""
    return " ".join(text.split())


def parse_swiggy_html(filename: str) -> ReceiptData:
    with open(filename) as fp:
        html_content = fp.read()
    soup = BeautifulSoup(html_content, "html.parser")
    data = ReceiptData(
        order_id="",
        order_time="",
        customer_name="",
        delivery_address="",
        restaurant_name="",
        restaurant_address="",
        source_file=filename,
        items=[],
        subtotal=0.0,
        taxes=0,
        delivery_charge=0.0,
        packaging_charge=0.0,
        platform_fee=0.0,
        discounts=0.0,
        total=0.0,
        restaurant_fssai="",
        delivery_partner=""
    )

    # --- 1. Order Details ---
    # Finding Order No: explicitly searching for the label
    order_no_tag = soup.find(lambda tag: tag.name == "p" and "Order No:" in tag.text)
    if order_no_tag:
        # The number might be in a strong tag inside, or just text
        strong = order_no_tag.find("strong")
        if strong:
            data.order_id = clean_text(strong.text)
        else:
            # Fallback for the top header style
            parent_td = order_no_tag.find_parent("td")
            h5_tag = parent_td.find("h5") if parent_td else None
            if h5_tag:
                data.order_id = clean_text(h5_tag.text)

    # Finding Order Time
    time_tag = soup.find(lambda tag: tag.name == "p" and "Order placed at:" in tag.text)
    if time_tag and time_tag.find("strong"):
        data.order_time = clean_text(time_tag.find("strong").text)

    # --- 2. Restaurant & Customer Details ---
    # These are often in a table with text labels "Ordered from:" and "Delivery To:"

    # Restaurant
    ordered_from_lbl = soup.find(
        lambda tag: tag.name == "p" and "Ordered from:" in tag.text
    )
    if ordered_from_lbl:
        parent_td = ordered_from_lbl.find_parent("td")
        if parent_td:
            res_name_tag = parent_td.find("h5")
            res_addr_tag = parent_td.find(
                "p", class_=False, recursive=False
            )  # The address p often has no class
            # Note: The structure in your file puts the address in a <p> after the <h5>
            # Let's look for the next <p> sibling of the <h5>
            if res_name_tag:
                data.restaurant_name = clean_text(res_name_tag.text)
                # Address is usually the next sibling element or inside the same cell
                address_p = res_name_tag.find_next_sibling("p")
                if address_p:
                    data.restaurant_address = clean_text(address_p.text)

    # Customer
    delivery_to_lbl = soup.find(
        lambda tag: tag.name == "p" and "Delivery To:" in tag.text
    )
    if delivery_to_lbl:
        parent_td = delivery_to_lbl.find_parent("td")
        if parent_td:
            # Name is usually the first <p> after the label, or a specific bold <p>
            # Based on your HTML: Label <p>, Name <p bold>, Address <h5...>, Address <h5...>
            siblings = list(parent_td.find_all(recursive=False))

            # Start index after the label
            label_index = -1
            for i, sib in enumerate(siblings):
                if "Delivery To:" in sib.text:
                    label_index = i
                    break

            if label_index != -1 and label_index + 1 < len(siblings):
                data.customer_name = clean_text(siblings[label_index + 1].text)

                # Combine remaining h5s for address
                addr_parts = []
                for sib in siblings[label_index + 2 :]:
                    if sib.name == "h5":
                        addr_parts.append(clean_text(sib.text))
                data.delivery_address = ", ".join(addr_parts)

    # --- 3. Items & Totals ---
    # We look for the main table body
    # Identifying the table by the header "Item Name"
    item_header = soup.find("th", text=re.compile("Item Name"))
    if item_header:
        # Move up to the table
        table = item_header.find_parent("table")
        tbody = table.find("tbody")

        # Iterate over all rows in tbody
        # Note: Your HTML has weird nesting (tr inside span inside span), so strict structure might fail.
        # We will iterate all 'tr' inside tbody.
        rows = tbody.find_all("tr")

        for row in rows:
            cols = row.find_all("td")
            if not cols:
                continue  # Header row or spacer

            # Check if this is an Item row or a Total row based on content
            row_text = row.get_text(strip=True)

            # --- Extract Pricing Breakdown ---
            if "Item Total" in row_text:
                data.subtotal = clean_price(cols[-1].text)
            elif "Platform Fee" in row_text:
                data.platform_fee = clean_price(cols[-1].text)
            elif "Delivery Fee" in row_text:
                data.delivery_charge = clean_price(cols[-1].text)
            elif "Discount Applied" in row_text:
                data.discounts = clean_price(
                    cols[-1].text
                )  # This might return negative
                data.discounts = abs(data.discounts)  # Store as positive magnitude
            elif "Taxes" in row_text:
                data.taxes = clean_price(cols[-1].text)
            elif "Order Total" in row_text:
                data.total = clean_price(cols[-1].text)
            elif "Restaurant Packaging" in row_text:
                data.packaging_charge = clean_price(cols[-1].text)

            # --- Extract Items ---
            # Item rows usually have 3 columns: Name, Qty, Price.
            # And they DO NOT contain keywords like "Total", "Fee", "Tax", "Paid Via".
            elif len(cols) == 3 and not any(
                k in row_text for k in ["Total", "Fee", "Tax", "Paid", "Discount"]
            ):
                # Ensure it's a valid item row (sometimes spacers have 3 empty cols)
                name = clean_text(cols[0].text)
                qty_text = clean_text(cols[1].text)
                price_text = clean_text(cols[2].text)

                if name and qty_text and price_text:
                    try:
                        qty = int(qty_text)
                        # The price column in receipts is usually the line total.
                        # Unit price might need calculation or is implied if qty=1
                        line_total = clean_price(price_text)
                        unit_price = line_total / qty if qty > 0 else 0

                        item = OrderItem(
                            name=name,
                            quantity=qty,
                            unit_price=unit_price,
                            total_price=line_total,
                        )
                        data.items.append(item)
                    except ValueError:
                        pass  # specific row parse failed

    return data


def parse_multiple_htmls(receipt_paths: List[str]) -> List[ReceiptData]:
    """Process multiple receipt HTML files."""
    results = []
    for path in tqdm(receipt_paths):
        try:
            data = parse_swiggy_html(path)
            results.append(data)
            exit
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
# --- Usage Example ---
# Assuming 'html_content' variable holds the string from your prompt

# html_content = """... paste your html string here ..."""
# receipt = parse_swiggy_html(html_content, "Your Swiggy order...html")
# print(receipt)
