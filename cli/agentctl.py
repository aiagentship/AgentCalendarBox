"""
AgentCalendarBox - ACP CLI (agentctl)
===================================
Agent Control Protocol CLI for managing agents and workflows.
"""

import json
import sys
from typing import Optional
from uuid import UUID

import click
import httpx
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.tree import Tree
from rich.progress import Progress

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
    """agentctl - Agent Control Protocol CLI for orchestration."""
    ctx.ensure_object(dict)
    ctx.obj['API_URL'] = api_url
    ctx.obj['JSON_OUTPUT'] = json_output


# =====================================================
# AGENT MANAGEMENT
# =====================================================

@cli.group()
def agent():
    """Manage autonomous agents."""
    pass


@agent.command(name='list')
@click.pass_context
def list_agents(ctx):
    """List all registered agents."""
    
    try:
        response = httpx.get(
            f"{ctx.obj['API_URL']}/agents/",
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            table = Table(title="Registered Agents")
            table.add_column("ID", style="cyan", no_wrap=True)
            table.add_column("Name", style="white")
            table.add_column("Type", style="magenta")
            table.add_column("Status", style="green")
            table.add_column("Permissions", style="yellow")
            
            for agent in data:
                permissions = ", ".join(agent.get('permissions', [])[:3]) + "..." if len(agent.get('permissions', [])) > 3 else ", ".join(agent.get('permissions', []))
                table.add_row(
                    agent['agent_id'],
                    agent['name'],
                    agent.get('agent_type', 'N/A'),
                    agent['status'],
                    permissions
                )
            
            console.print(table)
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error listing agents: {e}[/red]")
        sys.exit(1)


@agent.command(name='ping')
@click.argument('agent_id')
@click.pass_context
def ping_agent(ctx, agent_id):
    """Ping an agent to update last seen timestamp."""
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/agents/{agent_id}/ping",
            timeout=30.0
        )
        response.raise_for_status()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps({"success": True}, indent=2))
        else:
            console.print(f"[green]Agent {agent_id} pinged successfully[/green]")
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error pinging agent: {e}[/red]")
        sys.exit(1)


@agent.command(name='availability')
@click.argument('agent_ids', nargs=-1, required=True)
@click.option('--start', required=True, help='Start time (ISO 8601)')
@click.option('--end', required=True, help='End time (ISO 8601)')
@click.pass_context
def check_availability(ctx, agent_ids, start, end):
    """Check agent availability."""
    
    payload = {
        "agent_ids": list(agent_ids),
        "start_time": start,
        "end_time": end
    }
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/agents/availability",
            json=payload,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            console.print("\n[bold]Agent Availability Check[/bold]\n")
            
            for agent in data:
                status = "[green]✓ Available[/green]" if agent['available'] else "[red]✗ Busy[/red]"
                console.print(f"\n[bold]{agent['name']}[/bold] ({agent['agent_id']}) - {status}")
                
                if not agent['available'] and agent.get('conflicts'):
                    console.print("  Conflicts:")
                    for c in agent['conflicts']:
                        console.print(f"    • {c['event']}: {c['overlap_start']} - {c['overlap_end']}")
                        
                if agent.get('next_available'):
                    console.print(f"  [yellow]Next available:[/yellow] {agent['next_available']}")
                    
    except httpx.HTTPError as e:
        console.print(f"[red]Error checking availability: {e}[/red]")
        sys.exit(1)


# =====================================================
# WORKFLOW COMMANDS
# =====================================================

@cli.command()
@click.option('--initiator', required=True, help='Initiator agent ID')
@click.option('--title', required=True, help='Event title')
@click.option('--time', required=True, help='Event time (ISO 8601)')
@click.option('--participants', help='Comma-separated participant agent IDs')
@click.option('--wait', is_flag=True, help='Wait for workflow completion')
@click.pass_context
def schedule(ctx, initiator, title, time, participants, wait):
    """Execute scheduling workflow."""
    
    from datetime import datetime
    
    payload = {
        "workflow_type": "scheduling",
        "initiator_agent_id": initiator,
        "context": {
            "event_data": {
                "title": title,
                "start_time": time,
                "end_time": (datetime.fromisoformat(time) + __import__('datetime').timedelta(hours=1)).isoformat(),
                "agent_ids": participants.split(',') if participants else []
            }
        }
    }
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/acp/schedule",
            json=payload,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            console.print(Panel(
                f"[bold]Workflow ID:[/bold] {data['workflow_id']}\n"
                f"[bold]Status:[/bold] {data['status']}\n"
                f"[bold]Trace ID:[/bold] {data['trace_id']}\n"
                f"[bold]Progress:[/bold] Step {data['current_step']}/{data['total_steps']}",
                title="Scheduling Workflow Started",
                border_style="blue"
            ))
            
            if wait:
                console.print("\n[yellow]Waiting for workflow completion...[/yellow]")
                # Polling implementation would go here
                    
    except httpx.HTTPError as e:
        console.print(f"[red]Error starting workflow: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option('--event-id', help='Event ID to resolve conflicts for')
@click.option('--initiator', required=True, help='Initiator agent ID')
@click.pass_context
def resolve_conflicts(ctx, event_id, initiator):
    """Execute conflict resolution workflow."""
    
    payload = {
        "workflow_type": "conflict_resolution",
        "initiator_agent_id": initiator,
        "target_event_id": event_id,
        "context": {"event_id": event_id}
    }
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/acp/resolve-conflicts",
            json=payload,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            console.print(Panel(
                f"[bold]Workflow ID:[/bold] {data['workflow_id']}\n"
                f"[bold]Trace ID:[/bold] {data['trace_id']}",
                title="Conflict Resolution Started",
                border_style="yellow"
            ))
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error resolving conflicts: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option('--status', help='Filter by status')
@click.pass_context
def monitor(ctx, status):
    """Monitor active agent workflows."""
    
    params = {}
    if status:
        params['status'] = status
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/acp/monitor",
            params=params,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            if not data:
                console.print("[yellow]No active workflows[/yellow]")
                return
            
            table = Table(title="Active Workflows")
            table.add_column("Workflow ID", style="cyan")
            table.add_column("Status", style="green")
            table.add_column("Progress", style="yellow")
            table.add_column("Trace ID", style="dim")
            
            for wf in data:
                progress = f"{wf['current_step']}/{wf['total_steps']}"
                status_style = {
                    'completed': '[green]✓[/green]',
                    'failed': '[red]✗[/red]',
                    'running': '[blue]◉[/blue]'
                }.get(wf['status'], wf['status'])
                
                table.add_row(
                    str(wf['workflow_id'])[:8],
                    status_style,
                    progress,
                    str(wf.get('trace_id', 'N/A'))[:8]
                )
            
            console.print(table)
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error monitoring workflows: {e}[/red]")
        sys.exit(1)


# =====================================================
# CONFLICT COMMANDS
# =====================================================

@cli.group()
def conflicts():
    """Manage scheduling conflicts."""
    pass


@conflicts.command(name='list')
@click.option('--status', help='Filter by status')
@click.option('--event-id', help='Filter by event ID')
@click.pass_context
def list_conflicts(ctx, status, event_id):
    """List detected conflicts."""
    
    params = {}
    if status:
        params['status'] = status
    if event_id:
        params['event_id'] = event_id
    
    try:
        response = httpx.get(
            f"{ctx.obj['API_URL']}/conflicts/",
            params=params,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            if not data:
                console.print("[green]No conflicts detected[/green]")
                return
            
            table = Table(title="Scheduling Conflicts")
            table.add_column("ID", style="cyan", width=8)
            table.add_column("Type", style="magenta")
            table.add_column("Status", style="yellow")
            table.add_column("Detected", style="white")
            
            for c in data:
                table.add_row(
                    str(c['id'])[:8],
                    c.get('conflict_type', 'N/A'),
                    c['status'],
                    str(c.get('created_at', 'N/A'))[:16]
                )
            
            console.print(table)
            console.print(f"\nTotal conflicts: {len(data)}")
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error listing conflicts: {e}[/red]")
        sys.exit(1)


# =====================================================
# DIGEST COMMANDS
# =====================================================

@cli.command()
@click.option('--type', 'digest_type', default='daily', type=click.Choice(['daily', 'weekly', 'monthly']))
@click.option('--json-output', is_flag=True, help='Output as JSON')
@click.pass_context
def digest(ctx, digest_type, json_output):
    """Generate scheduling digest."""
    
    payload = {
        "digest_type": digest_type
    }
    
    try:
        response = httpx.post(
            f"{ctx.obj['API_URL']}/digest/",
            json=payload,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
        if json_output or ctx.obj['JSON_OUTPUT']:
            click.echo(json.dumps(data, indent=2))
        else:
            console.print(Panel(
                f"[bold]Period:[/bold] {data['period_start'][:10]} to {data['period_end'][:10]}\n\n"
                f"[bold]Events Scheduled:[/bold] {data['events_scheduled']}\n"
                f"[bold]Conflicts Detected:[/bold] {len(data['conflicts_detected'])}\n"
                f"[bold]Renewals Due:[/bold] {data['renewals_due']}\n\n"
                f"[bold]Actions Taken:[/bold]\n" + 
                "\n".join(f"  • {a}" for a in data['actions']),
                title=f"{digest_type.title()} Digest",
                border_style="green"
            ))
            
    except httpx.HTTPError as e:
        console.print(f"[red]Error generating digest: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    cli()
