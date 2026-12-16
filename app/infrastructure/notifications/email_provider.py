import asyncio
import smtplib
from email.message import EmailMessage
from typing import Dict, Any, Optional
from tenacity import retry, stop_after_attempt, wait_exponential
from app.domain.interfaces.notification_provider import INotificationProvider
from app.core.config import settings


class EmailNotificationProvider(INotificationProvider):
    """
    Email Notification Provider (SMTP / SendGrid Async Client).
    """

    def __init__(self, smtp_host: str = "", smtp_port: int = 0):
        self.smtp_host = smtp_host or settings.SMTP_HOST
        self.smtp_port = smtp_port or settings.SMTP_PORT

    def _send(self, subject: str, body: str, recipients: list[str]) -> bool:
        if not (self.smtp_host and settings.SMTP_FROM_EMAIL and recipients):
            return False
        mail = EmailMessage()
        mail["Subject"] = subject
        mail["From"] = settings.SMTP_FROM_EMAIL
        mail["To"] = ", ".join(recipients)
        mail.set_content(body)
        with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as server:
            server.starttls()
            if settings.SMTP_USERNAME:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(mail)
        return True

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def send_alert(self, title: str, message: str, severity: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
        recipients = settings.NOTIFICATION_EMAILS
        body = f"Severity: {severity}\n\n{message}\n\nMetadata: {metadata or {}}"
        return await asyncio.to_thread(self._send, title, body, recipients)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def send_report(self, report_title: str, report_markdown: str, recipient: str) -> bool:
        return await asyncio.to_thread(self._send, report_title, report_markdown, [recipient])
