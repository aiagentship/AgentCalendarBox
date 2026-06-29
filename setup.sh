#!/bin/bash
# AgentCalendarBox Setup Script

set -e

echo "==============================="
echo "AgentCalendarBox Setup"
echo "==============================="
echo ""

# Check prerequisites
echo "Checking prerequisites..."

if ! command -v python3 &> /dev/null; then
    echo "Python 3 is required but not installed."
    exit 1
fi

if ! command -v docker &> /dev/null; then
    echo "Docker is required but not installed."
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    echo "Docker Compose is required but not installed."
    exit 1
fi

echo "✓ Prerequisites met"
echo ""

# Create virtual environment
echo "Creating Python virtual environment..."
python3 -m venv venv
source venv/bin/activate || . venv/Scripts/activate

echo "Installing dependencies..."
pip install -r requirements.txt

echo "✓ Dependencies installed"
echo ""

# Copy environment file
if [ ! -f .env ]; then
    echo "Creating .env file from template..."
    cp .env.example .env
    echo "✓ Created .env file"
    echo ""
    echo "⚠️ IMPORTANT: Please edit .env file with your configuration"
fi

# Start services
echo "Starting services with Docker Compose..."
docker-compose up -d postgres redis

echo "Waiting for PostgreSQL to be ready..."
sleep 10

# Run schema initialization
echo "Initializing database schema..."
docker-compose exec -T postgres psql -U postgres -d agentcalendar < db/schema.sql || true

echo ""
echo "==============================="
echo "Setup Complete!"
echo "==============================="
echo ""
echo "Next steps:"
echo "1. Review and update .env file"
echo "2. Start the API server: python -m uvicorn main:app --reload"
echo "3. Access API docs at http://localhost:8000/docs"
echo ""
echo "CLI Commands:"
echo "  agentcal create-event --help"
echo "  agentctl agent list"
echo ""
