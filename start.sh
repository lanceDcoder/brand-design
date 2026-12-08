#!/bin/bash

# Deriv Grid Bot - Quick Start Script
# This script starts the backend and frontend development servers

set -e

echo "=========================================="
echo "  Deriv Grid Bot - Starting Development"
echo "=========================================="
echo ""

# Check if Docker is available
if command -v docker &> /dev/null; then
    echo "Docker detected. Starting with Docker Compose..."
    echo ""
    
    # Generate Fernet key if needed
    if [ ! -f backend/.env ]; then
        echo "Creating backend .env file..."
        cp backend/.env.example backend/.env
        
        # Generate secret keys
        SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))" 2>/dev/null || echo "dev-secret-key-change-in-production")
        FERNET_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" 2>/dev/null || echo "dev-fernet-key-change-in-production")
        
        sed -i "s/your-super-secret-key-change-this/$SECRET_KEY/" backend/.env
        sed -i "s/your-fernet-key-for-token-encryption/$FERNET_KEY/" backend/.env
        
        echo "✓ Generated secret keys in backend/.env"
    fi
    
    if [ ! -f frontend/.env.local ]; then
        echo "Creating frontend .env.local file..."
        cp frontend/.env.example frontend/.env.local
        echo "✓ Created frontend/.env.local"
    fi
    
    echo ""
    echo "Starting services with Docker Compose..."
    docker-compose up --build
    
else
    echo "Docker not found. Starting services manually..."
    echo ""
    
    # Check for Python
    if ! command -v python3 &> /dev/null; then
        echo "ERROR: Python 3 is required but not installed."
        exit 1
    fi
    
    # Check for Node.js
    if ! command -v node &> /dev/null; then
        echo "ERROR: Node.js is required but not installed."
        exit 1
    fi
    
    # Start backend
    echo "Starting backend..."
    cd backend
    
    if [ ! -d "venv" ]; then
        echo "Creating Python virtual environment..."
        python3 -m venv venv
    fi
    
    source venv/bin/activate
    pip install -r requirements.txt -q
    
    if [ ! -f .env ]; then
        cp .env.example .env
        echo "✓ Created backend/.env (edit with your values)"
    fi
    
    # Start backend in background
    python -m app.db.init_db
    uvicorn app.api.main:app --host 127.0.0.1 --port 8000 --reload &
    BACKEND_PID=$!
    
    cd ..
    
    # Start frontend
    echo "Starting frontend..."
    cd frontend
    
    if [ ! -d "node_modules" ]; then
        echo "Installing frontend dependencies..."
        npm install
    fi
    
    if [ ! -f .env.local ]; then
        cp .env.example .env.local
        echo "✓ Created frontend/.env.local"
    fi
    
    npm run dev &
    FRONTEND_PID=$!
    
    cd ..
    
    echo ""
    echo "=========================================="
    echo "  Services Started!"
    echo "=========================================="
    echo ""
    echo "  Backend:  http://localhost:8000"
    echo "  Frontend: http://localhost:3000"
    echo "  API Docs: http://localhost:8000/docs"
    echo ""
    echo "Press Ctrl+C to stop all services"
    echo ""
    
    # Wait for processes
    trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
    wait
fi
