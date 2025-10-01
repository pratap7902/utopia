#!/bin/bash

echo "🚀 Setting up Qdrant + Neo4j for Code RAG (macOS M1)"
echo "=================================================="

# Check if Docker is running
if ! docker info >/dev/null 2>&1; then
    echo "❌ Docker is not running. Please start Docker Desktop."
    exit 1
fi

echo "🐳 Starting containers..."
docker-compose up -d

echo "⏳ Waiting for services to start..."

# Wait for Neo4j
echo "📊 Waiting for Neo4j..."
until docker exec neo4j-code cypher-shell -u neo4j -p coderag123 "RETURN 1" >/dev/null 2>&1; do
    sleep 2
done
echo "✅ Neo4j is ready!"

# Wait for Qdrant
echo "🔍 Waiting for Qdrant..."
until curl -s http://localhost:6333/health >/dev/null 2>&1; do
    sleep 2
done
echo "✅ Qdrant is ready!"

echo ""
echo "🎉 Setup complete!"
echo ""
echo "📋 Service URLs:"
echo "  • Qdrant API: http://localhost:6333"
echo "  • Qdrant Web UI: http://localhost:6333/dashboard"
echo "  • Neo4j Browser: http://localhost:7474"
echo "  • Neo4j Bolt: bolt://localhost:7687"
echo ""
echo "🔐 Credentials:"
echo "  • Neo4j: neo4j/coderag123"
echo "  • Qdrant: No authentication (local)"
echo ""
echo "🚀 Next steps:"
echo "  1. pip install -r requirements.txt"
echo "  2. python test_setup.py"
echo "  3. Start indexing your codebase!"
echo ""
echo "🛑 To stop: docker-compose down"