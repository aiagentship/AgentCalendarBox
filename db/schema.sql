-- AgentCalendarBox PostgreSQL Schema
-- Events, Schedules, Agents, and Audit Logs

-- Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- =====================================================
-- CORE TABLES
-- =====================================================

-- Events table - stores all calendar events
CREATE TABLE events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(500) NOT NULL,
    description TEXT,
    event_type VARCHAR(50) DEFAULT 'meeting', -- meeting, demo, review, standup, etc.
    
    -- Time fields
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    timezone VARCHAR(50) DEFAULT 'UTC',
    
    -- Recurrence
    is_recurring BOOLEAN DEFAULT FALSE,
    recurrence_rule TEXT, -- RRULE format
    recurrence_id UUID REFERENCES events(id), -- Link to parent recurring event
    
    -- Location
    location TEXT,
    virtual_link TEXT,
    
    -- Participants
    organizer_id VARCHAR(100),
    organizer_email VARCHAR(255),
    participants JSONB DEFAULT '[]'::jsonb, -- [{name, email, agent_id, role, status}]
    
    -- Metadata
    source VARCHAR(50) DEFAULT 'manual', -- manual, slack, email, teams, api
    external_id VARCHAR(255), -- Google Calendar, Outlook ID
    tags JSONB DEFAULT '[]'::jsonb,
    priority VARCHAR(20) DEFAULT 'medium', -- low, medium, high, critical
    
    -- Status
    status VARCHAR(20) DEFAULT 'scheduled', -- scheduled, confirmed, cancelled, completed
    visibility VARCHAR(20) DEFAULT 'private', -- public, private, confidential
    
    -- Reminders
    reminders JSONB DEFAULT '[]'::jsonb, -- [{type: email/slack, minutes_before, sent}]
    
    -- Audit
    created_by VARCHAR(100),
    updated_by VARCHAR(100),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT valid_time_range CHECK (end_time > start_time),
    CONSTRAINT valid_duration CHECK (EXTRACT(EPOCH FROM (end_time - start_time)) / 60 <= 1440) -- Max 24 hours
);

-- Create indexes on events
CREATE INDEX idx_events_start_time ON events (start_time);
CREATE INDEX idx_events_end_time ON events (end_time);
CREATE INDEX idx_events_time_range ON events (start_time, end_time);
CREATE INDEX idx_events_organizer ON events (organizer_id);
CREATE INDEX idx_events_recurring ON events (is_recurring);
CREATE INDEX idx_events_recurring_id ON events (recurrence_id);
CREATE INDEX idx_events_external_id ON events (external_id);
CREATE INDEX idx_events_status ON events (status);
CREATE INDEX idx_events_priority ON events (priority);
CREATE INDEX idx_events_participants GIN ON events USING GIN (participants);

-- Full-text search index on events
CREATE INDEX idx_events_search ON events 
USING gin(to_tsvector('english', coalesce(title, '') || ' ' || coalesce(description, '')));

-- Agents table - registered autonomous agents
CREATE TABLE agents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_id VARCHAR(100) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    agent_type VARCHAR(50), -- AgentCRMBox, AgentERP, AgentHRBox, etc.
    description TEXT,
    
    -- Capabilities
    permissions JSONB DEFAULT '[]'::jsonb, -- ["create_event", "read_event", "update_event", "delete_event"]
    
    -- Connection info
    webhook_url TEXT,
    api_key_hash TEXT,
    
    -- Status
    status VARCHAR(20) DEFAULT 'active', -- active, inactive, suspended
    last_seen_at TIMESTAMPTZ,
    
    -- Settings
    config JSONB DEFAULT '{}'::jsonb,
    
    -- Audit
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_agents_agent_id ON agents (agent_id);
CREATE INDEX idx_agents_type ON agents (agent_type);
CREATE INDEX idx_agents_status ON agents (status);

-- Agent availability (when agents can schedule events)
CREATE TABLE agent_availability (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_id UUID REFERENCES agents(id) ON DELETE CASCADE,
    day_of_week INTEGER CHECK (day_of_week BETWEEN 0 AND 6), -- 0=Sunday
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    is_available BOOLEAN DEFAULT TRUE,
    timezone VARCHAR(50) DEFAULT 'UTC',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_avail_agent ON agent_availability (agent_id);

-- Agent bookings (when agents are booked)
CREATE TABLE agent_bookings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_id UUID REFERENCES agents(id) ON DELETE CASCADE,
    event_id UUID REFERENCES events(id) ON DELETE CASCADE,
    booking_type VARCHAR(50), -- assigned, tentative, blocked
    
    UNIQUE(agent_id, event_id)
);

CREATE INDEX idx_bookings_agent ON agent_bookings (agent_id);
CREATE INDEX idx_bookings_event ON agent_bookings (event_id);

-- =====================================================
-- CONFLICTS & RESOLUTION
-- =====================================================

-- Conflicts table - detected scheduling conflicts
CREATE TABLE conflicts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_id UUID REFERENCES events(id) ON DELETE CASCADE,
    conflicting_event_id UUID REFERENCES events(id) ON DELETE CASCADE,
    
    -- Conflict details
    conflict_type VARCHAR(50), -- overlapping, resource_unavailable, participant_unavailable
    overlap_start TIMESTAMPTZ NOT NULL,
    overlap_end TIMESTAMPTZ NOT NULL,
    
    -- Suggested resolution
    suggested_start TIMESTAMPTZ,
    suggested_end TIMESTAMPTZ,
    suggested_reason TEXT,
    
    -- Status
    status VARCHAR(20) DEFAULT 'detected', -- detected, acknowledged, resolved, ignored
    resolved_by VARCHAR(100),
    resolved_at TIMESTAMPTZ,
    resolution_action TEXT,
    
    -- Audit
    detected_at TIMESTAMPTZ DEFAULT NOW(),
    detected_by VARCHAR(100)
);

CREATE INDEX idx_conflicts_event ON conflicts (event_id);
CREATE INDEX idx_conflicts_conflicting ON conflicts (conflicting_event_id);
CREATE INDEX idx_conflicts_status ON conflicts (status);
CREATE INDEX idx_conflicts_time ON conflicts (overlap_start, overlap_end);

-- =====================================================
-- NOTIFICATIONS & DIGESTS
-- =====================================================

-- Notifications table - reminders and alerts
CREATE TABLE notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_id UUID REFERENCES events(id) ON DELETE CASCADE,
    notification_type VARCHAR(50) NOT NULL, -- reminder, conflict, digest, system
    
    -- Recipient
    recipient_type VARCHAR(50), -- email, slack, teams, webhook
    recipient_address TEXT NOT NULL, -- email, webhook URL, channel
    
    -- Content
    subject TEXT,
    body TEXT,
    
    -- Schedule
    scheduled_at TIMESTAMPTZ NOT NULL,
    sent_at TIMESTAMPTZ,
    
    -- Status
    status VARCHAR(20) DEFAULT 'pending', -- pending, sent, failed, cancelled
    retry_count INTEGER DEFAULT 0,
    error_message TEXT,
    
    -- Metadata
    metadata JSONB DEFAULT '{}'::jsonb,
    
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_notif_event ON notifications (event_id);
CREATE INDEX idx_notif_status ON notifications (status);
CREATE INDEX idx_notif_scheduled ON notifications (scheduled_at);

-- Digests table - scheduled summaries
CREATE TABLE digests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    digest_type VARCHAR(50) NOT NULL, -- daily, weekly, monthly
    recipient_type VARCHAR(50) NOT NULL,
    recipient_address TEXT NOT NULL,
    
    -- Content
    data JSONB NOT NULL,
    events_count INTEGER DEFAULT 0,
    conflicts_count INTEGER DEFAULT 0,
    renewals_count INTEGER DEFAULT 0,
    
    -- Status
    generated_at TIMESTAMPTZ DEFAULT NOW(),
    sent_at TIMESTAMPTZ,
    status VARCHAR(20) DEFAULT 'pending',
    
    -- Period covered
    period_start TIMESTAMPTZ,
    period_end TIMESTAMPTZ
);

CREATE INDEX idx_digests_type ON digests (digest_type);
CREATE INDEX idx_digests_status ON digests (status);

-- =====================================================
-- AUDIT & COMPLIANCE
-- =====================================================

-- Audit log - immutable record of all actions
CREATE TABLE audit_log (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    action VARCHAR(100) NOT NULL, -- event_created, event_updated, etc.
    entity_type VARCHAR(50) NOT NULL, -- event, agent, conflict, etc.
    entity_id UUID NOT NULL,
    
    -- Who performed the action
    actor_type VARCHAR(50), -- user, agent, system
    actor_id VARCHAR(100),
    actor_email VARCHAR(255),
    
    -- Where did it come from
    source VARCHAR(50), -- api, cli, mcp, acp, slack, email
    ip_address INET,
    user_agent TEXT,
    
    -- What changed
    previous_state JSONB,
    new_state JSONB,
    
    -- Context
    reason TEXT,
    compliance_check VARCHAR(50), -- passed, failed, warning
    
    -- Timestamp
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_audit_entity ON audit_log (entity_type, entity_id);
CREATE INDEX idx_audit_actor ON audit_log (actor_id);
CREATE INDEX idx_audit_action ON audit_log (action);
CREATE INDEX idx_audit_time ON audit_log (created_at);

-- Compliance rules table
CREATE TABLE compliance_rules (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_name VARCHAR(255) NOT NULL,
    rule_type VARCHAR(50) NOT NULL, -- sensitive_meeting, max_attendees, recording_required
    description TEXT,
    
    -- Rules
    conditions JSONB NOT NULL,
    action VARCHAR(50), -- warn, block, require_approval
    
    -- Status
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- =====================================================
-- MCP/ACP INTEGRATION
-- =====================================================

-- MCP requests - incoming scheduling requests from channels
CREATE TABLE mcp_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id VARCHAR(100) UNIQUE NOT NULL,
    
    -- Source channel
    channel VARCHAR(50) NOT NULL, -- slack, teams, email, webhook
    channel_id VARCHAR(255), -- Slack channel ID, email thread ID
    
    -- Raw and parsed content
    raw_payload JSONB NOT NULL,
    parsed_intent VARCHAR(100), -- create_event, query_events, update_event
    parsed_data JSONB,
    
    -- NLP extraction
    extracted_title TEXT,
    extracted_time TIMESTAMPTZ,
    extracted_participants JSONB,
    confidence_score DECIMAL(3,2),
    
    -- Processing
    status VARCHAR(20) DEFAULT 'received', -- received, parsing, processing, completed, failed
    error_message TEXT,
    
    -- Result
    event_id UUID REFERENCES events(id),
    response_payload JSONB,
    
    -- Timestamps
    received_at TIMESTAMPTZ DEFAULT NOW(),
    processed_at TIMESTAMPTZ,
    responded_at TIMESTAMPTZ
);

CREATE INDEX idx_mcp_channel ON mcp_requests (channel);
CREATE INDEX idx_mcp_status ON mcp_requests (status);
CREATE INDEX idx_mcp_event ON mcp_requests (event_id);

-- ACP workflows - orchestrated agent workflows
CREATE TABLE acp_workflows (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workflow_id VARCHAR(100) UNIQUE NOT NULL,
    workflow_type VARCHAR(50) NOT NULL, -- scheduling, conflict_resolution, reminder
    
    -- Context
    initiator_agent_id VARCHAR(100),
    target_event_id UUID REFERENCES events(id),
    
    -- Steps
    steps JSONB DEFAULT '[]'::jsonb,
    current_step INTEGER DEFAULT 0,
    
    -- Status
    status VARCHAR(20) DEFAULT 'pending', -- pending, running, completed, failed, cancelled
    
    -- Timestamps
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    
    -- Results
    result JSONB,
    error_message TEXT,
    
    -- Trace
    trace_id VARCHAR(100),
    spans JSONB DEFAULT '[]'::jsonb,
    
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_acp_workflow_id ON acp_workflows (workflow_id);
CREATE INDEX idx_acp_status ON acp_workflows (status);
CREATE INDEX idx_acp_event ON acp_workflows (target_event_id);

-- =====================================================
-- FUNCTIONS & TRIGGERS
-- =====================================================

-- Update timestamp function
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Apply update timestamp triggers
CREATE TRIGGER update_events_updated_at BEFORE UPDATE ON events
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_agents_updated_at BEFORE UPDATE ON agents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Audit log trigger function
CREATE OR REPLACE FUNCTION audit_trigger()
RETURNS TRIGGER AS $$
DECLARE
    actor_id_val VARCHAR(100) := current_setting('app.current_actor_id', true);
    actor_type_val VARCHAR(50) := current_setting('app.current_actor_type', true);
    source_val VARCHAR(50) := current_setting('app.current_source', true);
BEGIN
    IF TG_OP = 'DELETE' THEN
        INSERT INTO audit_log (action, entity_type, entity_id, actor_type, actor_id, source, previous_state)
        VALUES (TG_TABLE_NAME || '_deleted', TG_TABLE_NAME, OLD.id, actor_type_val, actor_id_val, source_val, to_jsonb(OLD));
        RETURN OLD;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO audit_log (action, entity_type, entity_id, actor_type, actor_id, source, previous_state, new_state)
        VALUES (TG_TABLE_NAME || '_updated', TG_TABLE_NAME, NEW.id, actor_type_val, actor_id_val, source_val, to_jsonb(OLD), to_jsonb(NEW));
        RETURN NEW;
    ELSIF TG_OP = 'INSERT' THEN
        INSERT INTO audit_log (action, entity_type, entity_id, actor_type, actor_id, source, new_state)
        VALUES (TG_TABLE_NAME || '_created', TG_TABLE_NAME, NEW.id, actor_type_val, actor_id_val, source_val, to_jsonb(NEW));
        RETURN NEW;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Apply audit triggers to events
CREATE TRIGGER audit_events_trigger
    AFTER INSERT OR UPDATE OR DELETE ON events
    FOR EACH ROW EXECUTE FUNCTION audit_trigger();

CREATE TRIGGER audit_agents_trigger
    AFTER INSERT OR UPDATE OR DELETE ON agents
    FOR EACH ROW EXECUTE FUNCTION audit_trigger();

CREATE TRIGGER audit_conflicts_trigger
    AFTER INSERT OR UPDATE OR DELETE ON conflicts
    FOR EACH ROW EXECUTE FUNCTION audit_trigger();

-- Conflict detection function
CREATE OR REPLACE FUNCTION detect_conflicts()
RETURNS TRIGGER AS $$
BEGIN
    -- Check for overlapping events
    INSERT INTO conflicts (
        event_id,
        conflicting_event_id,
        conflict_type,
        overlap_start,
        overlap_end,
        detected_at
    )
    SELECT 
        NEW.id,
        e.id,
        'overlapping',
        GREATEST(NEW.start_time, e.start_time),
        LEAST(NEW.end_time, e.end_time),
        NOW()
    FROM events e
    WHERE e.id != NEW.id
      AND e.status = 'scheduled'
      AND e.start_time < NEW.end_time
      AND e.end_time > NEW.start_time
      AND NOT EXISTS (
          SELECT 1 FROM conflicts c
          WHERE c.event_id = NEW.id AND c.conflicting_event_id = e.id
      );
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply conflict detection trigger
CREATE TRIGGER detect_conflicts_trigger
    AFTER INSERT OR UPDATE ON events
    FOR EACH ROW EXECUTE FUNCTION detect_conflicts();

-- =====================================================
-- SEED DATA
-- =====================================================

-- Default compliance rules
INSERT INTO compliance_rules (rule_name, rule_type, description, conditions, action) VALUES
('External Attendee Max', 'max_attendees', 'Meetings with external participants limited to 10 attendees',
 '{"max_attendees": 10, "external_required": true}', 'warn'),

('Sensitive Meeting Recording', 'recording_required', 'Meetings with sensitive topics require recording',
 '{"keywords": ["confidential", "nda", "financial", "acquisition"], "min_priority": "high"}', 'require_approval'),

('No Weekend Scheduling', 'time_restriction', 'Prevent automatic scheduling on weekends',
 '{"blocked_days": [0, 6], "blocked_days_description": "Saturday and Sunday"}', 'block'),

('Late Night Restriction', 'time_restriction', 'No meetings after 10 PM or before 7 AM',
 '{"earliest_hour": 7, "latest_hour": 22}', 'warn');

-- Sample agents
INSERT INTO agents (agent_id, name, agent_type, description, permissions, status) VALUES
('AgentCRMBox',
 'CRM Agent',
 'crm',
 'Handles customer relationship events, demos, and sales meetings',
 '["create_event", "read_event", "update_event", "query_availability"]',
 'active'),

('AgentERP',
 'ERP Agent',
 'erp',
 'Manages resource scheduling and operational events',
 '["create_event", "read_event", "check_resources", "allocate_resources"]',
 'active'),

('AgentHRBox',
 'HR Agent',
 'hr',
 'Handles HR-related meetings, interviews, and team schedules',
 '["create_event", "read_event", "update_event", "query_staff_availability", "assign_staff"]',
 'active');
