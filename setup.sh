#!/bin/bash

# Complete Code RAG Setup with Docker Compose
# Uses proven Vespa version from Onyx production system

set -e

echo "Setting up Code RAG system with Docker Compose"
echo "=============================================="

# Create project directory structure
echo "Creating project structure..."
mkdir -p codebase notebooks output src config

# Create basic FastAPI service
cat > src/main.py << 'EOF'
from fastapi import FastAPI
from pydantic import BaseModel
import logging

app = FastAPI(title="Code RAG API", version="1.0.0")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class HealthResponse(BaseModel):
    status: str
    message: str

@app.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="healthy", message="Code RAG service is running")

@app.get("/")
async def root():
    return {"message": "Code RAG API - Ready for indexing!"}

@app.post("/index")
async def index_codebase():
    # TODO: Implement codebase indexing
    return {"message": "Indexing functionality coming soon!"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
EOF

# Create config file
cat > config/settings.py << 'EOF'
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    vespa_host: str = "localhost"
    vespa_port: int = 8080
    neo4j_url: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "coderag123"
    redis_host: str = "localhost"
    redis_port: int = 6379
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    log_level: str = "INFO"

    class Config:
        env_file = ".env"

settings = Settings()
EOF

# Create environment file
cat > .env << 'EOF'
# Code RAG Configuration
VESPA_HOST=vespa
NEO4J_URL=bolt://neo4j:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=coderag123
REDIS_HOST=redis
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
LOG_LEVEL=info

# Docker configuration
COMPOSE_PROJECT_NAME=code-rag
EOF

# Create example notebook
cat > notebooks/code_rag_demo.ipynb << 'EOF'
{
 "cells": [
  {
   "cell_type": "markdown",
   "metadata": {},
   "source": [
    "# Code RAG System Demo\n",
    "This notebook demonstrates the Graph + Vector RAG system for code."
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "import requests\n",
    "from neo4j import GraphDatabase\n",
    "from sentence_transformers import SentenceTransformer\n",
    "import os\n",
    "\n",
    "# Connect to services\n",
    "vespa_url = \"http://vespa:8080\"\n",
    "neo4j_url = os.getenv(\"NEO4J_URL\", \"bolt://neo4j:7687\")\n",
    "api_url = \"http://code-indexer:8000\"\n",
    "\n",
    "print(\"Code RAG Demo Ready!\")"
   ]
  },
  {
   "cell_type": "code",
   "execution_count": null,
   "metadata": {},
   "outputs": [],
   "source": [
    "# Test connections\n",
    "try:\n",
    "    response = requests.get(f\"{api_url}/health\", timeout=5)\n",
    "    print(f\"API Status: {response.json()}\")\n",
    "except Exception as e:\n",
    "    print(f\"API Error: {e}\")\n",
    "\n",
    "try:\n",
    "    driver = GraphDatabase.driver(neo4j_url, auth=(\"neo4j\", \"coderag123\"))\n",
    "    with driver.session() as session:\n",
    "        result = session.run(\"RETURN 'Neo4j Connected!' as message\")\n",
    "        print(f\"Neo4j: {result.single()['message']}\")\n",
    "    driver.close()\n",
    "except Exception as e:\n",
    "    print(f\"Neo4j Error: {e}\")"
   ]
  }
 ],
 "metadata": {
  "kernelspec": {
   "display_name": "Python 3",
   "language": "python",
   "name": "python3"
  },
  "language_info": {
   "name": "python",
   "version": "3.11.7"
  }
 },
 "nbformat": 4,
 "nbformat_minor": 4
}
EOF

# Create .dockerignore
cat > .dockerignore << 'EOF'
.git
.gitignore
README.md
.env
.DS_Store
*.log
__pycache__
*.pyc
.pytest_cache
.coverage
.vscode
.idea
EOF

echo "Starting services with Docker Compose..."
docker-compose up -d

echo "Waiting for services to be ready..."
sleep 30

# Test services
echo "Testing services..."

echo "Testing Neo4j..."
if curl -s http://localhost:7474 > /dev/null; then
    echo "✅ Neo4j ready at http://localhost:7474"
else
    echo "❌ Neo4j not ready"
fi

echo "Testing Vespa..."
if curl -s http://localhost:19071/ApplicationStatus > /dev/null; then
    echo "✅ Vespa ready at http://localhost:8080"
else
    echo "❌ Vespa not ready - checking logs..."
    docker-compose logs vespa | tail -10
fi

echo "Testing Redis..."
if docker-compose exec -T redis redis-cli ping 2>/dev/null | grep -q PONG; then
    echo "✅ Redis ready"
else
    echo "❌ Redis not ready"
fi

echo "Testing API service..."
sleep 10
if curl -s http://localhost:8000/health > /dev/null; then
    echo "✅ API service ready at http://localhost:8000"
else
    echo "❌ API service not ready - checking logs..."
    docker-compose logs code_indexer | tail -5
fi

echo ""
echo "Setup complete!"
echo "=================="
echo ""
echo "Access points:"
echo "• Neo4j Browser: http://localhost:7474 (neo4j/coderag123)"
echo "• Vespa: http://localhost:8080"
echo "• API Service: http://localhost:8000"
echo "• Jupyter Lab: http://localhost:8888"
echo ""
echo "Commands:"
echo "• View logs: docker-compose logs [service_name]"
echo "• Stop all: docker-compose down"
echo "• Restart: docker-compose restart [service_name]"
echo ""
echo "Your codebase should be placed in the ./codebase/ directory"
echo "Notebooks are in ./notebooks/ directory"