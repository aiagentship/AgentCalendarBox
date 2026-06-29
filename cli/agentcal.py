"""
AgentCalendarBox - CLI Commands
===============================
Command line interface for event management.
"""

from datetime import datetime, timedelta
from typing import Optional
import json
import sys

import click
import httpx
from rich.console import Console
from rich.table import Table
from rich.json import JSON as RichJSON
from rich.panel import Panel

from app.config import settings

console = Console()

# API base URL
API_BASE = f"http://{settings.HOST}:{settings.PORT}"


@click.group()
@click.version_option(version=settings.APP_VERSION)
@click.option('--api-url', default=API_BASE, help='API base URL')
@click.option('--json-output', is_flag=True, help='Output as JSON')
@click.pass_context
def cli(ctx, api_url, json_output):
    """AgentCalendarBox CLI - Manage calendar events for agents."""
    ctx.ensure_object(dict)
    ctx.obj['API_URL'] = api_url
    ctx.obj['JSON_OUTPUT'] = json_output


# =====================================================
# EVENT COMMANDS
# =====================================================

@cli.command()
@click.option('--title', required=True, help='Event title')
@click.option('--time', required=True, help='Start time (ISO 8601 format)')
@click.option('--duration', default=60, help='Duration in minutes (default: 60)')
@click.option('--end-time', help='End time (overrides duration)')
@click.option('--description', help='Event description')
@click.option('--location', help='Event location')
@click.option('--type', 'event_type', default='meeting', help='Event type (meeting, demo, review, standup)')
@click.option('--priority', default='medium', help='Priority (low, medium, high, critical)')
@click.option('--participant', multiple=True, help='Participant (can use multiple times)')
@click.option('--email', multiple=True, help='Participant email')
@click.option('--tags', help='Comma-separated tags')
@click.pass_context
def create_event(ctx, title, time, duration, end_time, description, location, event_type, priority, participant, email, tags):
    """Create a new calendar event."""
    
    start_time = datetime.fromisoformat(time)
    
    if end_time:
        end_dt = datetime.fromisoformat(end_time)
    else:
        end_dt = start_time + timedelta(minutes=duration)
    
    # Build participants list
    participants = []
    for i, name in enumerate(participant):
        p = {"name": name, "role": "attendee"}
        if i < len(email):
            p["email"] = email[i]
        participants.append(p)
    
    payload = {
        "title": title,
        "start_time": start_time.isoformat(),
        "end_time": end_dt.isoformat(),
        "event_type": event_type,
        "priority": priority,
        "description": description,
        "location": location,
        "participants": participants,
        "tags": tags.split(',') if tags else []
    }
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/events/create",
            json=payload,
            params={"actor_id": "cli:agentcal"},
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            console.print(Panel(
                f"[green]Event created successfully![/green]\n\n"
                f"[bold]ID:[/bold] {data['id']}\n"
                f"[bold]Title:[/bold] {data['title']}\n"
                f"[bold]Time:[/bold] {data['start_time']} to {data['end_time']}\n"
                f"[bold]Status:[/bold] {data['status']}",
                title="AgentCalendarBox",
                border_style="green"
            ))
    except httpx.HTTPError as e:
        console.print(f"[red]Error creating event: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option('--date', required=True, help='Date to list (YYYY-MM-DD)')
@click.option('--status', help='Filter by status')
@click.option('--type', 'event_type', help='Filter by event type')
@click.option('--limit', default=50, help='Maximum results')
@click.pass_context
def list_events(ctx, date, status, event_type, limit):
    """List events for a specific date."""
    
    params = {'date': date, 'page_size': limit}
    if status:
        params['status'] = status
    if event_type:
        params['event_type'] = event_type
    
    try:
        response = httpx.get(
            f"{ctx.obj['API_URL']}/events/",
            params=params,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            events = data.get('events', [])
            
            if not events:
                console.print(f"[yellow]No events found for {date}[/yellow]")
                return
            
            table = Table(title=f"Events for {date}")
            table.add_column("ID", style="cyan", no_wrap=True, width=8)
            table.add_column("Time", style="green", width=16)
            table.add_column("Title", style="white")
            table.add_column("Type", style="magenta", width=12)
            table.add_column("Status", style="blue", width=12)
            
            for event in events:
                start = datetime.fromisoformat(event['start_time'].replace('Z', '+00:00'))
                table.add_row(
                    str(event['id'])[:8],
                    start.strftime("%H:%M"),
                    event['title'],
                    event['event_type'],
                    event['status']
                )
            
            console.print(table)
            console.print(f"\nTotal: {data.get('total', 0)} events")
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error listing events: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.argument('event_id')
@click.pass_context
def delete_event(ctx, event_id):
    """Delete (cancel) an event by ID."""
    
    try:
        response = httpx.delete(
            f"{ctx.obj['API_URL']}/events/{event_id}",
            params={"actor_id": "cli:agentcal"},
            timeout=30.0
        )
        response.raise_for_status()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps({"success": True, "event_id": event_id}, indent=2))
        else:
            console.print(f"[green]Event {event_id} deleted successfully[/green]")
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error deleting event: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.argument('event_id')
@click.pass_context
def get_event(ctx, event_id):
    """Get event details by ID."""
    
    try:
        response = httpx.get(
            f"{ctx.obj['API_URL']}/events/{event_id}",
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            console.print(Panel(
                f"[bold]Title:[/bold] {data['title']}\n"
                f"[bold]Type:[/bold] {data['event_type']}\n"
                f"[bold]Time:[/bold] {data['start_time']} → {data['end_time']}\n"
                f"[bold]Location:[/bold] {data.get('location', 'N/A')}\n"
                f"[bold]Status:[/bold] {data['status']}\n"
                f"[bold]Priority:[/bold] {data.get('priority', 'N/A')}\n"
                f"[bold]Description:[/bold] {data.get('description', 'N/A')}",
                title=f"Event: {event_id[:8]}",
                border_style="blue"
            ))
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error fetching event: {e}[/red]")
        sys.exit(1)


# =====================================================
# RECURRING EVENTS
# =====================================================

@cli.command(name='create-recurring')
@click.option('--title', required=True, help='Event title')
@click.option('--interval', required=True, type=click.Choice(['daily', 'weekly', 'biweekly', 'monthly']), help='Recurrence interval')
@click.option('--start', required=True, help='Start date (YYYY-MM-DD)')
@click.option('--start-time', default='10:00', help='Start time (HH:MM)')
@click.option('--duration', default=60, help='Duration in minutes')
@click.option('--count', default=5, help='Number of occurrences')
@click.option('--location', help='Event location')
@click.pass_context
def create_recurring(ctx, title, interval, start, start_time, duration, count, location):
    """Create a series of recurring events."""
    
    start_dt = datetime.fromisoformat(f"{start}T{start_time}")
    
    payload = {
        "title": title,
        "interval": interval,
        "start_date": start_dt.isoformat(),
        "duration_minutes": duration,
        "recurrence_count": count,
        "location": location
    }
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/events/recurring",
            json=payload,
            params={"actor_id": "cli:agentcal"},
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps({"created": len(data), "events": data}, indent=2))
        else:
            console.print(f"[green]Created {len(data)} recurring events[/green]")
            for i, event in enumerate(data, 1):
                console.print(f"  {i}. {event['title']} - {event['start_time']}")
                
    except httpx.HTTPError as e:
        console.print(f"[red]Error creating recurring events: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    cli()
