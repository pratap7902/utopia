#!/bin/bash
# Index periscope-service codebase using the utopia indexer
# Usage: ./scripts/index_periscope.sh

set -e

# Ensure services are running
echo "Starting infrastructure services..."
docker-compose up -d neo4j qdrant

# Wait a few seconds for services to be ready
echo "Waiting for services to be ready..."
sleep 5

# Run indexing with proper environment variables
echo "Starting indexing process..."
docker-compose run --rm \
  -v /Users/chandrapratap/code/periscope-service:/workspace/periscope \
  -e UTOPIA_GRAPH_VECTOR__QDRANT_URL=http://qdrant:6333 \
  -e UTOPIA_GRAPH_VECTOR__NEO4J_URL=bolt://neo4j:7687 \
  -e UTOPIA_GRAPH_VECTOR__NEO4J_USER=neo4j \
  -e UTOPIA_GRAPH_VECTOR__NEO4J_PASSWORD=coderag123 \
  -e UTOPIA_ENV=dev \
  indexer \
  python -m utopia_indexer.cli.index /workspace/periscope --reset

echo "Indexing complete!"
