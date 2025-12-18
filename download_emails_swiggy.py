import imaplib
import email
import os
from email.header import decode_header
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv()

# --- CONFIGURATION ---
IMAP_SERVER = "imap.gmail.com"
EMAIL_USER = os.getenv("EMAIL_USER")
EMAIL_PASS = os.getenv("EMAIL_PASS")
TARGET_SENDER = os.getenv("SWIGGY_SENDER")
SAVE_FOLDER = os.getenv("DOWNLOAD_FOLDER")
# ---------------------

def clean_filename(subject):
    """Creates a safe filename from the subject line."""
    return "".join([c for c in subject if c.isalpha() or c.isdigit() or c==' ']).strip()

def get_html_body(msg):
    """Extracts the HTML body from the email object."""
    html_content = None
    
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition"))

            # Look for the HTML part (and ensure it's not an attachment itself)
            if content_type == "text/html" and "attachment" not in content_disposition:
                try:
                    html_content = part.get_payload(decode=True).decode()
                except:
                    # Fallback if utf-8 fails
                    html_content = part.get_payload(decode=True).decode('latin-1')
                break # Found the HTML, stop looking
    else:
        # Not multipart, just check if the content is html
        if msg.get_content_type() == "text/html":
            html_content = msg.get_payload(decode=True).decode()

    return html_content

def main():
    print("Downloading Swiggy Emails")
    downloads_path = os.path.join(SAVE_FOLDER, "swiggy")
    if not os.path.exists(downloads_path):
        os.makedirs(downloads_path)

    try:
        # 1. Connect to Gmail IMAP
        mail = imaplib.IMAP4_SSL(IMAP_SERVER)
        mail.login(EMAIL_USER, EMAIL_PASS)
        mail.select("inbox")

        # 2. Search using Gmail's X-GM-RAW extension
        # This filters by sender AND attachment on the server side
        search_query = f'X-GM-RAW "from:{TARGET_SENDER} has:attachment"'
        print(f"Searching for: {search_query} ...")
        
        status, messages = mail.search(None, search_query)
        
        email_ids = messages[0].split()
        print(f"Found {len(email_ids)} emails.")

        for num in tqdm(email_ids):
            # 3. Fetch the email content
            # (RFC822 fetches the whole email standard format)
            status, data = mail.fetch(num, "(RFC822)")
            
            for response_part in data:
                if isinstance(response_part, tuple):
                    # Parse the email bytes into an object
                    msg = email.message_from_bytes(response_part[1])
                    
                    # Decode Subject
                    subject, encoding = decode_header(msg["Subject"])[0]
                    if isinstance(subject, bytes):
                        subject = subject.decode(encoding if encoding else "utf-8")
                    
                    print(f"Processing: {subject}")

                    # 4. Extract HTML
                    html_body = get_html_body(msg)

                    if html_body:
                        safe_subject = clean_filename(subject)
                        filename = f"{safe_subject}_{num.decode()}.html"
                        filepath = os.path.join(downloads_path, filename)

                        with open(filepath, "w", encoding="utf-8") as f:
                            f.write(html_body)
                        print(f"Saved HTML: {filename}")
                    else:
                        print(f"Skipped (No HTML body found): {subject}")
                        
        mail.logout()
        print("Done.")

    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()