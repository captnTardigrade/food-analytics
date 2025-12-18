import os
import time

from zomato_insights import (
    extract_receipt_data,
    receipts_to_dataframe,
    process_multiple_receipts,
)

from swiggy_insights import parse_multiple_htmls

# Single file
# data = extract_receipt_data("./zomato/Order_ID_7479836567.pdf")
# print(data.to_json())

# Multiple files to DataFrame
filtered_receipts = map(
    lambda filename: "./zomato/" + filename,
    filter(
        lambda filename: filename.startswith("Order_ID"),
        os.listdir("zomato"),
    ),
)

receipts = process_multiple_receipts(list(filtered_receipts))
df = receipts_to_dataframe(receipts)
try:
    df.to_excel("./outputs/swiggy_all_orders.xlsx")
except PermissionError:
    df.to_excel(f"./outputs/swiggy_{time.time_ns()}.xlsx")


filtered_receipts = map(
    lambda filepath: "./swiggy_emails_imap_html_downloads/" + filepath,
    filter(
        lambda filename: filename.lower().startswith("your swiggy order")
        or filename.lower().startswith("your swiggy gourmet order"),
        os.listdir("swiggy_emails_imap_html_downloads"),
    ),
)

receipts = parse_multiple_htmls(filtered_receipts)
df = receipts_to_dataframe(receipts)

try:
    df.to_excel("./outputs/swiggy_all_orders.xlsx")
except PermissionError:
    df.to_excel(f"./outputs/swiggy_{time.time_ns()}.xlsx")
