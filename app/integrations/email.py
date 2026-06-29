"""
AgentCalendarBox - Email Integration
====================================
Send email notifications and reminders.
"""

from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, Any, Optional, List
import asyncio
import aiosmtplib

from app.config import settings


class EmailNotifier:
    """Email notification service."""
    
    def __init__(self):
        self.host = settings.SMTP_HOST
        self.port = settings.SMTP_PORT
        self.user = settings.SMTP_USER
        self.password = settings.SMTP_PASSWORD
        self.use_tls = settings.SMTP_TLS
        self.from_address = settings.EMAIL_FROM
    
    async def _send_email(
        self,
        to_addresses: List[str],
        subject: str,
        body: str,
        html_body: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send an email."""
        if not settings.EMAIL_ENABLED:
            return {"success": False, "error": "Email not enabled"}
        
        if not self.user or not self.password:
            return {"success": False, "error": "SMTP credentials not configured"}
        
        try:
            message = MIMEMultipart("alternative")
            message["Subject"] = subject
            message["From"] = self.from_address
            message["To"] = ", ".join(to_addresses)
            
            # Add plain text part
            message.attach(MIMEText(body, "plain"))
            
            # Add HTML part if provided
            if html_body:
                message.attach(MIMEText(html_body, "html"))
            
            # Connect and send
            smtp = aiosmtplib.SMTP(
                hostname=self.host,
                port=self.port,
                use_tls=self.use_tls
            )
            
            await smtp.connect()
            
            if not self.use_tls:
                await smtp.starttls()
            
            await smtp.login(self.user, self.password)
            await smtp.send_message(message)
            await smtp.quit()
            
            return {
                "success": True,
                "recipients": to_addresses
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    async def send_event_reminder(
        self,
        to_addresses: List[str],
        event: Dict[str, Any],
        minutes_before: int
    ) -> Dict[str, Any]:
        """Send event reminder email."""
        
        start_time = event.get('start_time', '')
        if isinstance(start_time, str) and len(start_time) > 16:
            start_time = start_time[:16]
        
        subject = f"Reminder: {event.get('title', 'Event')} in {minutes_before} minutes"
        
        body = f"""
Event Reminder
==============

Title: {event.get('title', 'Untitled Event')}
Time: {start_time}
Location: {event.get('location', 'TBD')}

Description:
{event.get('description', 'No description')}

---
Sent by AgentCalendarBox
"""
        
        html_body = f"""
<html>
<body style="font-family: Arial, sans-serif; max-width: 600px;">
    <h2 style="color: #0066cc;">📅 Event Reminder</h2>
    
    <p><strong>{event.get('title', 'Untitled Event')}</strong> starts in 
    <strong>{minutes_before} minutes</strong>.</p>
    
    <table style="background: #f5f5f5; padding: 15px; border-radius: 5px;">
        <tr>
            <td style="color: #666; width: 100px;">Time:</td>
            <td>{start_time}</td>
        </tr>
        <tr>
            <td style="color: #666;">Location:</td>
            <td>{event.get('location', 'TBD')}</td>
        </tr>
    </table>
    
    <p>{event.get('description', '')}</p>
    
    <hr>
    <p style="color: #999; font-size: 12px;">Sent by AgentCalendarBox</p>
</body>
</html>
"""
        
        return await self._send_email(
            to_addresses=to_addresses,
            subject=subject,
            body=body,
            html_body=html_body
        )
    
    async def send_digest(
        self,
        to_addresses: List[str],
        digest: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send digest email."""
        
        subject = "AgentCalendarBox Digest"
        
        # Build conflicts section
        conflicts_html = ""
        conflicts_text = ""
        
        for c in digest.get('conflicts_detected', []):
            conflicts_html += f"""
            <li><strong>{c.get('event')}</strong> conflicts with 
            <strong>{c.get('conflict')}</strong></li>
            """
            conflicts_text += f"- {c.get('event')} conflicts with {c.get('conflict')}\n"
        
        body = f"""
AgentCalendarBox Digest
========================

Events Scheduled: {digest.get('events_scheduled', 0)}
Conflicts Detected: {len(digest.get('conflicts_detected', []))}
Renewals Due: {digest.get('renewals_due', 0)}

Actions Taken:
{chr(10).join(f"- {a}" for a in digest.get('actions', []))}

{conflicts_text}

---
Sent by AgentCalendarBox
"""
        
        html_body = f"""
<html>
<body style="font-family: Arial, sans-serif; max-width: 600px;">
    <h2 style="color: #0066cc;">📅 AgentCalendarBox Digest</h2>
    
    <table style="width: 100%; background: #f5f5f5; padding: 15px; margin: 15px 0;">
        <tr>
            <td style="text-align: center;">
                <div style="font-size: 24px; font-weight: bold;">{digest.get('events_scheduled', 0)}</div>
                <div>Events</div>
            </td>
            <td style="text-align: center;">
                <div style="font-size: 24px; font-weight: bold; color: #cc0000;">
                    {len(digest.get('conflicts_detected', []))}
                </div>
                <div>Conflicts</div>
            </td>
            <td style="text-align: center;">
                <div style="font-size: 24px; font-weight: bold;">{digest.get('renewals_due', 0)}</div>
                <div>Renewals</div>
            </td>
        </tr>
    </table>
    
    <h3>Actions Taken</h3>
    <ul>
        {''.join(f'<li>{a}</li>' for a in digest.get('actions', []))}
    </ul>
    
    {'<h3>Conflicts Detected</h3><ul>' + conflicts_html + '</ul>' if conflicts_html else ''}
    
    <hr>
    <p style="color: #999; font-size: 12px;">Sent by AgentCalendarBox</p>
</body>
</html>
"""
        
        return await self._send_email(
            to_addresses=to_addresses,
            subject=subject,
            body=body,
            html_body=html_body
        )
