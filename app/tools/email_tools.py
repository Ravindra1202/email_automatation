# ============================================================
#
#  WHAT YOU LEARN HERE:
#  - In Gen-AI, "tools" are functions your agent can call
#  - @tool decorator makes a function available to LangChain agents
#  - Keep tools small and focused — one job each
#  - Tools can be tested independently of the agent
# ============================================================

import re
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from langchain_core.tools import tool
from datetime import datetime
from email.header import decode_header
import email
import imaplib
import os
from bs4 import BeautifulSoup
# from app.config.settings import get_settings


# ── Tool 1: Validate an email address ─────────────────────
@tool
def validate_email(address: str) -> bool:
    """Check if an email address looks valid."""
    pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
    return bool(re.match(pattern, address.strip()))


# ── Tool 2: Send an email via SMTP ────────────────────────
@tool
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email. Returns 'sent' or an error message."""
    smtp_config = {
         "smtp_host":  "smtp.gmail.com",
         "smtp_port":  587,
         "smtp_user":  os.getenv('EMAIL'),
        "smtp_password": os.getenv('PASSWORD') ,
    }

    print("smtp_config", smtp_config['smtp_host'])
    print("smtp_config", smtp_config['smtp_user'])
    print("smtp_config", smtp_config['smtp_password'])


    # Guard: if no SMTP creds configured, simulate sending
    if not smtp_config['smtp_user'] or not smtp_config['smtp_password']:
        print(f"[SIMULATED SEND] To: {to} | Subject: {subject}")
        return "SMTP credentials missing"
    
    try:
        msg = MIMEMultipart()
        msg["From"] = smtp_config["smtp_user"]
        msg["To"]      = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        # with smtplib.SMTP(s.smtp_host, s.smtp_port) as server:
        with smtplib.SMTP(
            smtp_config["smtp_host"],
            smtp_config["smtp_port"]
        ) as server:
            server.starttls()
            server.login(smtp_config['smtp_user'], smtp_config['smtp_password'])
            server.send_message(msg)

        return "Email sent"

    except Exception as e:
        print("EMAIL ERROR ===>", str(e))
        return f"error: {e}"


# ── Tool 3: Save email as a draft (simulate) ───────────────
@tool
def save_draft(subject: str, body: str, recipient: str = "") -> str:
    """Save email as a local draft (prints to console for learning)."""
    print(f"\n📁 DRAFT SAVED\nTo: {recipient}\nSubject: {subject}\n{body}\n")
    return "draft_saved"


# ── Tool 4: Fetch emails from Gmail IMAP ──────────────────

@tool
def fetch_emails_by_date(
    start_date: str,
    end_date: str,
    folder: str = "INBOX"
) -> list:
    """
    Fetch emails from Gmail within date range.
    """
    try:

        imap_host = "imap.gmail.com"
        imap_user = os.getenv("EMAIL")
        imap_password = os.getenv("PASSWORD")

        mail = imaplib.IMAP4_SSL(imap_host, 993)
        mail.login(imap_user, imap_password)

        mail.select(folder)

        # Convert dates
        start = datetime.strptime(start_date, "%d-%m-%Y")
        end = datetime.strptime(end_date, "%d-%m-%Y")

        search_criteria = (
            f'SINCE "{start.strftime("%d-%b-%Y")}" '
            f'BEFORE "{end.strftime("%d-%b-%Y")}"'
        )

        status, messages = mail.search(None, search_criteria)

        emails = []

        if status == "OK":

            for num in messages[0].split():

                _, msg_data = mail.fetch(num, "(RFC822)")

                for response_part in msg_data:

                    if not isinstance(response_part, tuple):
                        continue

                    msg = email.message_from_bytes(response_part[1])

                    # =========================
                    # Decode Subject Properly
                    # =========================
                    raw_subject = msg.get("Subject", "")

                    decoded_subject = decode_header(raw_subject)

                    subject_parts = []

                    for part, encoding in decoded_subject:

                        if isinstance(part, bytes):

                            subject_parts.append(
                                part.decode(
                                    encoding or "utf-8",
                                    errors="ignore"
                                )
                            )
                        else:
                            subject_parts.append(part)

                    subject = "".join(subject_parts)

                    # =========================
                    # From + Date
                    # =========================
                    sender = msg.get("From", "")
                    date = msg.get("Date", "")

                    body = ""

                    # =========================
                    # Extract Body
                    # =========================
                    if msg.is_multipart():

                        for part in msg.walk():

                            content_type = part.get_content_type()
                            disposition = str(
                                part.get("Content-Disposition")
                            )

                            # Ignore attachments
                            if "attachment" in disposition:
                                continue

                            try:

                                payload = part.get_payload(
                                    decode=True
                                )

                                if not payload:
                                    continue

                                charset = (
                                    part.get_content_charset()
                                    or "utf-8"
                                )

                                decoded_body = payload.decode(
                                    charset,
                                    errors="ignore"
                                )

                                # HTML Email
                                if content_type == "text/html":

                                    soup = BeautifulSoup(
                                        decoded_body,
                                        "html.parser"
                                    )

                                    body = soup.get_text(
                                        separator="\n",
                                        strip=True
                                    )

                                    break

                                # Plain Text Email
                                elif content_type == "text/plain":

                                    body = decoded_body.strip()

                            except Exception as e:
                                print("BODY PARSE ERROR:", e)

                    else:

                        payload = msg.get_payload(decode=True)

                        if payload:

                            decoded_body = payload.decode(
                                errors="ignore"
                            )

                            soup = BeautifulSoup(
                                decoded_body,
                                "html.parser"
                            )

                            body = soup.get_text(
                                separator="\n",
                                strip=True
                            )

                    # Clean body
                    body = body.replace("\r", "").strip()

                    emails.append({
                        "date": date,
                        "subject": subject,
                        "body": body,
                        "from": sender,
                    })

        mail.close()
        mail.logout()

        return emails

    except Exception as e:

        print("FETCH TOOL ERROR ===>", str(e))

        return []

# ── All tools in one list (useful for binding to an agent) ─
ALL_TOOLS = [validate_email, send_email, save_draft, fetch_emails_by_date]
