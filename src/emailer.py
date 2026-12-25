import os
import smtplib
from dotenv import load_dotenv
from email.utils import formataddr
from email.message import EmailMessage
from utils.formatter import to_html, to_plain

load_dotenv(override=True)

def send_email(to, subject, body):
    msg = EmailMessage()
    msg["From"] = formataddr(("My Data Assistant", os.environ["BOT_EMAIL"]))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(to_plain(body))
    msg.add_alternative(to_html(body).replace("\n", "<br>\n"), subtype="html")

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
        server.starttls()
        server.login(os.environ["BOT_EMAIL"], os.environ["BOT_EMAIL_PASSWORD"])
        server.send_message(msg)

if __name__ == "__main__":
    send_email(os.environ["BOT_EMAIL"], "Test", "Email works!")
    print("Sent")