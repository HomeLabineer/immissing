"""Sends one email over SMTP. Errors come back as short sentences an admin can act on,
and never contain the password.
"""

from __future__ import annotations

import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from typing import Any

TIMEOUT = 20


class SendError(Exception):
    """Why a message didn't go out, in words for the History page."""


def _port(config: dict[str, Any]) -> int:
    security = config.get("security") or "starttls"
    default = {"starttls": 587, "tls": 465, "none": 25}.get(security, 587)
    try:
        return int(config.get("port") or default)
    except ValueError as e:
        raise SendError("The port isn't a number") from e


def build(config: dict[str, Any], to: str, subject: str, body: str) -> EmailMessage:
    sender = str(config.get("from") or "").strip()
    if "@" not in parseaddr(sender)[1]:
        raise SendError("The From address is missing or not an email address")
    if "@" not in parseaddr(to)[1]:
        raise SendError(f"{to or 'An empty address'} isn't an email address")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=parseaddr(sender)[1].split("@")[-1])
    message.set_content(body)
    return message


def send(config: dict[str, Any], to: str, subject: str, body: str) -> None:
    """Blocking. Run it in a worker thread."""
    host = str(config.get("host") or "").strip()
    if not host:
        raise SendError("No mail server is set")
    port = _port(config)
    security = config.get("security") or "starttls"
    username = str(config.get("username") or "")
    password = str(config.get("password") or "")
    message = build(config, to, subject, body)
    context = ssl.create_default_context()
    where = f"{host}:{port}"
    try:
        if security == "tls":
            client: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT, context=context)
        else:
            client = smtplib.SMTP(host, port, timeout=TIMEOUT)
        with client:
            client.ehlo()
            if security == "starttls":
                if not client.has_extn("starttls"):
                    raise SendError(f"{where} doesn't offer STARTTLS. Try TLS on port 465")
                client.starttls(context=context)
                client.ehlo()
            if username:
                client.login(username, password)
            client.send_message(message)
    except SendError:
        raise
    except smtplib.SMTPAuthenticationError as e:
        raise SendError("The mail server refused the username or password") from e
    except smtplib.SMTPSenderRefused as e:
        raise SendError(f"The mail server refused the From address: {_reply(e.smtp_error)}") from e
    except smtplib.SMTPRecipientsRefused as e:
        reasons = "; ".join(_reply(err[1]) for err in e.recipients.values())
        raise SendError(f"The mail server refused {to}: {reasons}") from e
    except smtplib.SMTPNotSupportedError as e:
        raise SendError("The mail server doesn't accept a login here. Check the security setting") from e
    except smtplib.SMTPResponseException as e:
        raise SendError(f"The mail server said {e.smtp_code}: {_reply(e.smtp_error)}") from e
    except ssl.SSLError as e:
        raise SendError(f"The secure connection to {where} failed ({e.reason or 'TLS error'}). Check the security setting") from e
    except socket.gaierror as e:
        raise SendError(f"Can't find the mail server {host}") from e
    except (TimeoutError, socket.timeout) as e:
        raise SendError(f"The mail server {where} didn't answer in time") from e
    except ConnectionRefusedError as e:
        raise SendError(f"The mail server {where} refused the connection") from e
    except (smtplib.SMTPException, OSError) as e:
        raise SendError(f"Sending through {where} failed: {type(e).__name__}") from e


def _reply(raw: bytes | str) -> str:
    text = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
    text = " ".join(text.split())
    half = len(text) // 2
    # Some servers repeat their whole answer
    if len(text) % 2 == 1 and text[:half] == text[half + 1 :]:
        text = text[:half]
    return text[:200]
