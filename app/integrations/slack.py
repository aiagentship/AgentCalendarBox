"""
AgentCalendarBox - Slack Integration
====================================
Send notifications and handle Slack interactions.
"""

import json
from typing import Dict, Any, Optional
from datetime import datetime

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from app.config import settings


class SlackNotifier:
    """Slack notification service."""
    
    def __init__(self, bot_token: Optional[str] = None):
        self.bot_token = bot_token or settings.SLACK_BOT_TOKEN
        self.client = WebClient(token=self.bot_token) if self.bot_token else None
    
    async def send_message(
        self,
        channel: str,
        text: str,
        blocks: Optional[list] = None,
        thread_ts: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send a message to a Slack channel."""
        if not self.client:
            raise ValueError("Slack bot token not configured")
        
        try:
            kwargs = {
                "channel": channel,
                "text": text
            }
            
            if blocks:
                kwargs["blocks"] = blocks
            
            if thread_ts:
                kwargs["thread_ts"] = thread_ts
            
            response = self.client.chat_postMessage(**kwargs)
            
            return {
                "success": True,
                "message_ts": response.get("ts"),
                "channel": response.get("channel")
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    async def send_digest(
        self,
        channel: str,
        digest: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send a formatted digest message."""
        
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "AgentCalendarBox Digest",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "fields": [
                    {
                        "type": "mrkdwn",
                        "text": f"*Events Scheduled:*\n{digest.get('events_scheduled', 0)}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Conflicts Detected:*\n{len(digest.get('conflicts_detected', []))}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Renewals Due:*\n{digest.get('renewals_due', 0)}"
                    }
                ]
            }
        ]
        
        # Add conflicts if any
        conflicts = digest.get('conflicts_detected', [])
        if conflicts:
            blocks.append({"type": "divider"})
            
            for conflict in conflicts[:3]:  # Limit to 3 conflicts
                blocks.append({
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            f"*Conflict Detected*\n"
                            f"`{conflict.get('event', 'Unknown')}` overlaps with "
                            f"`{conflict.get('conflict', 'Unknown')}`\n"
                            f"Suggested time: `{conflict.get('suggested_time', 'N/A')}`"
                        )
                    }
                })
        
        # Add actions
        actions = digest.get('actions', [])
        if actions:
            blocks.append({"type": "divider"})
            action_text = "\n".join([f"• {a}" for a in actions])
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Actions Taken:*\n{action_text}"
                }
            })
        
        return await self.send_message(
            channel=channel,
            text="AgentCalendarBox Digest",
            blocks=blocks
        )
    
    async def send_event_reminder(
        self,
        channel: str,
        event: Dict[str, Any],
        minutes_before: int
    ) -> Dict[str, Any]:
        """Send event reminder."""
        
        start_time = event.get('start_time', '')
        if isinstance(start_time, str):
            start_time = start_time[:16] if len(start_time) > 16 else start_time
        
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"Event in {minutes_before} minutes",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*{event.get('title', 'Untitled Event')}*\n"
                        f"Time: {start_time}\n"
                        f"Location: {event.get('location', 'TBD')}\n"
                    )
                }
            }
        ]
        
        if event.get('virtual_link'):
            blocks.append({
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {
                            "type": "plain_text",
                            "text": "Join Meeting",
                            "emoji": True
                        },
                        "url": event['virtual_link']
                    }
                ]
            })
        
        return await self.send_message(
            channel=channel,
            text=f"Reminder: {event.get('title', 'Event')} starts in {minutes_before} minutes",
            blocks=blocks
        )


class SlackWebhookHandler:
    """Handle incoming Slack webhooks."""
    
    @staticmethod
    def verify_request(
        signing_secret: str,
        request_body: bytes,
        timestamp: str,
        signature: str
    ) -> bool:
        """Verify Slack request signature."""
        import hmac
        import hashlib
        
        if not signing_secret:
            return True  # Skip verification if no secret
        
        basestring = f"v0:{timestamp}:{request_body.decode()}".encode()
        my_signature = 'v0=' + hmac.new(
            signing_secret.encode(),
            basestring,
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(my_signature, signature)
