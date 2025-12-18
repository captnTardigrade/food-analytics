import imaplib
import email
import os
from dotenv import load_dotenv
from email.header import decode_header
from tqdm import tqdm

load_dotenv()

# --- CONFIGURATION ---
EMAIL_USER = os.getenv("EMAIL_USER")
EMAIL_PASS = os.getenv("EMAIL_PASS")  # Use App Password, NOT regular password
TARGET_SENDER = os.getenv("ZOMATO_SENDER")
DOWNLOAD_FOLDER = os.getenv("DOWNLOAD_FOLDER")

def clean_filename(filename):
    """
    Decodes the filename and removes unsafe characters.
    """
    decoded_header = decode_header(filename)[0]
    filename_bytes, encoding = decoded_header
    
    if encoding:
        filename = filename_bytes.decode(encoding)
    else:
        # If it's already a string (or no encoding specified)
        if isinstance(filename_bytes, bytes):
            filename = filename_bytes.decode()
        else:
            filename = filename_bytes

    # Remove characters that might break file systems
    return "".join(c for c in filename if c.isalnum() or c in (' ', '.', '_', '-')).strip()

def download_attachments():
    print("Downloading Zomato Receipts")
    # Create the download folder if it doesn't exist
    downloads_path = os.path.join(DOWNLOAD_FOLDER, "zomato")
    if not os.path.exists(downloads_path):
        os.makedirs(downloads_path)

    try:
        # 1. Connect to Gmail IMAP
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(EMAIL_USER, EMAIL_PASS)

        # 2. Select the Inbox
        mail.select("INBOX")

        # 3. Search for emails from the specific sender
        # search_criteria = f'(FROM "{TARGET_SENDER}")'
        status, messages = mail.search(None, f'FROM "{TARGET_SENDER}"')
        
        if status != "OK":
            print("No messages found or error in search.")
            return

        email_ids = messages[0].split()
        print(f"Found {len(email_ids)} emails from {TARGET_SENDER}. Processing...")

        # 4. Iterate through emails (Newest to Oldest)
        for email_id in tqdm(reversed(email_ids)):
            # Fetch the email body (RFC822)
            res, msg_data = mail.fetch(email_id, "(RFC822)")
            
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    # Parse the email bytes into a message object
                    msg = email.message_from_bytes(response_part[1])
                    
                    subject, encoding = decode_header(msg["Subject"])[0]
                    if isinstance(subject, bytes):
                        subject = subject.decode(encoding if encoding else "utf-8")
                    
                    print(f"Checking email: {subject}")

                    # 5. Walk through the email parts to find attachments
                    for part in msg.walk():
                        # If the part is multipart, it's a container, so skip it
                        if part.get_content_maintype() == "multipart":
                            continue
                            
                        # If the part has no Content-Disposition, skip it
                        if part.get("Content-Disposition") is None:
                            continue

                        # Check if it is actually an attachment
                        filename = part.get_filename()
                        
                        if filename:
                            clean_name = clean_filename(filename)
                            filepath = os.path.join(downloads_path, clean_name)
                            
                            # Don't overwrite if file exists (optional logic)
                            if not os.path.isfile(filepath):
                                with open(filepath, "wb") as f:
                                    f.write(part.get_payload(decode=True))
                                print(f"   -> Downloaded: {clean_name}")
                            else:
                                print(f"   -> Skipped (exists): {clean_name}")

        mail.logout()
        print("Done.")

    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    download_attachments()