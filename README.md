# Food Analytics
A simple project that parses your Swiggy and Zomato food receipts from your inbox into Excel.

The goal is to perform interesting analysis on food spending habits on a personal level.

## How to Run
1. Clone the repo and install the dependencies (`pip install` or ``uv install``)
    
    This project uses [uv](https://docs.astral.sh/uv/)
2. Make sure your Gmail has IMAP turned on.

      To turn on IMAP in Gmail, open Gmail in a web browser, click the gear icon for settings, go to "See all settings," select the "Forwarding and POP/IMAP" tab, and then choose "Enable IMAP." Finally, click "Save Changes.

2. Get your Google App Password (this is not your gmail password)
    1. Go to [Google Security](https://myaccount.google.com/security)
    2. Select Two-factor authentication
    3. Enter your password
    4. Tap on the number shown on your phone
    5. Scroll down and select "App Passwords"
    6. Tap on the number shown on your phone
    7. Enter an app name (whatever you want)
    8. Copy the pass phrase shown (this will not be shown again)

3. Setup `.env`
    1. Copy the contents from .env.example into a new file called .env
    2. Replace the `EMAIL_USER` with your email address and `EMAIL_PASS` with the pass phrase (from the previous step)
3. Run `main.py`


     ```bash
     uv run main.py
     ```


4. The Excel files can be found in the `outputs` folders.