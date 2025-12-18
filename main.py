import os
import time

from dotenv import load_dotenv

load_dotenv()

from download_attachments_zomato import (
    download_attachments as download_zomato_attachments,
)
from download_emails_swiggy import main as download_swiggy_attachments

from zomato_insights import (
    receipts_to_dataframe,
    process_multiple_receipts,
)

from swiggy_insights import parse_multiple_htmls

downloads_folder = os.getenv("DOWNLOAD_FOLDER")
outputs_folder = os.getenv("OUTPUT_FOLDER")


# Multiple files to DataFrame
def parse_zomato():
    download_zomato_attachments()
    filtered_receipts = map(
        lambda filename: os.path.join(downloads_folder, "zomato", filename),
        filter(
            lambda filename: filename.startswith("Order_ID"),
            os.listdir(os.path.join(downloads_folder, "zomato")),
        ),
    )

    receipts = process_multiple_receipts(list(filtered_receipts))
    df = receipts_to_dataframe(receipts)
    try:
        df.to_excel(f"./{outputs_folder}/zomato_all_orders.xlsx")
    except PermissionError:
        df.to_excel(f"./{outputs_folder}/zomato_{time.time_ns()}.xlsx")

    return df


def parse_swiggy():
    download_swiggy_attachments()
    filtered_receipts = map(
        lambda filepath: os.path.join(downloads_folder, "swiggy", filepath),
        filter(
            lambda filename: filename.lower().startswith("your swiggy order")
            or filename.lower().startswith("your swiggy gourmet order"),
            os.listdir(os.path.join(downloads_folder, "swiggy")),
        ),
    )

    receipts = parse_multiple_htmls(list(filtered_receipts))
    df = receipts_to_dataframe(receipts)

    try:
        df.to_excel(f"./{outputs_folder}/swiggy_all_orders.xlsx")
    except PermissionError:
        df.to_excel(f"./{outputs_folder}/swiggy_{time.time_ns()}.xlsx", index=False)

    return df


if __name__ == "__main__":
    import pandas as pd

    z_df = parse_zomato()
    s_df = parse_swiggy()

    df = pd.concat((z_df, s_df))

    try:
        df.to_excel(os.path.join(outputs_folder, "combined.xlsx"), index=False)
    except PermissionError:
        df.to_excel(
            os.path.join(outputs_folder, f"combined_{time.time_ns()}.xlsx"), index=False
        )
