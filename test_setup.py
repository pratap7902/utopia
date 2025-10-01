#!/usr/bin/env python3
"""
Test script to verify Graph + Vector RAG setup on macOS M1.
"""

import requests
import time
import sys
import platform
import subprocess
from pathlib import Path

def get_system_info():
    """Get system information."""
    print(f"🍎 System: {platform.system()} {platform.release()}")
    print(f"🏗️ Architecture: {platform.machine()}")
    print(f"🐍 Python: {sys.version.split()[0]}")
    
def test_docker_containers():
    """Test if Docker containers are running."""
    try:
        result = subprocess.run(['docker', 'ps'], capture_output=True, text=True)
        containers = result.stdout
        
        neo4j_running = 'neo4j-code' in containers
        qdrant_running = 'qdrant-code' in containers
        
        print(f"🐳 Docker Containers:")
        print(f"   Neo4j: {'✅ Running' if neo4j_running else '❌ Not running'}")
        print(f"   Qdrant: {'✅ Running' if qdrant_running else '❌ Not running'}")
        
        if not neo4j_running:
            print("   • Start Neo4j: docker-compose up -d neo4j")
        if not qdrant_running:
            print("   • Start Qdrant: docker-compose up -d qdrant")
            
        return neo4j_running and qdrant_running
        
    except Exception as e:
        print(f"❌ Docker check failed: {e}")
        return False

def test_qdrant():
    """Test Qdrant connectivity."""
    try:
        print("🔍 Testing Qdrant connection...")
        response = requests.get("http://localhost:6333/health", timeout=10)
        if response.status_code == 200:
            print("✅ Qdrant: Connected and ready")
            
            # Test collections endpoint
            try:
                collections_response = requests.get("http://localhost:6333/collections", timeout=5)
                if collections_response.status_code == 200:
                    collections = collections_response.json()
                    print(f"✅ Qdrant: API working, {len(collections.get('result', {}).get('collections', []))} collections found")
                else:
                    print("⚠️ Qdrant: Connected but API may have issues")
            except:
                print("⚠️ Qdrant: Connected but collections endpoint not ready")
                
            return True
        else:
            print(f"❌ Qdrant: HTTP {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print("❌ Qdrant: Connection refused - container may not be running")
        print("   Try: docker-compose up -d")
        return False
    except Exception as e:
        print(f"❌ Qdrant: {e}")
        return False

def test_neo4j():
    """Test Neo4j connectivity."""
    try:
        print("📊 Testing Neo4j connection...")
        from neo4j import GraphDatabase
        
        driver = GraphDatabase.driver(
            "bolt://localhost:7687", 
            auth=("neo4j", "coderag123")
        )
        
        with driver.session() as session:
            result = session.run("RETURN 'Hello Neo4j' as message, datetime() as now")
            record = result.single()
            if record:
                print("✅ Neo4j: Connected and ready")
                print(f"   Message: {record['message']}")
                driver.close()
                return True
                
    except ImportError:
        print("❌ Neo4j: Python driver not installed")
        print("   Try: pip install neo4j")
        return False
    except Exception as e:
        print(f"❌ Neo4j: Connection failed - {e}")
        print("   Check container: docker logs neo4j-code")
        return False

def test_embedding_model():
    """Test embedding model loading."""
    try:
        print("🧠 Testing embedding model...")
        from sentence_transformers import SentenceTransformer
        
        print("   Loading model (this may take a moment on first run)...")
        model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
        
        # Test embedding generation
        test_texts = ["def hello_world():", "class MyClass:", "import numpy as np"]
        embeddings = model.encode(test_texts)
        
        if len(embeddings) == 3 and len(embeddings[0]) == 384:
            print("✅ Embedding Model: Loaded and working")
            print(f"   Generated {len(embeddings)} embeddings of dimension {len(embeddings[0])}")
            return True
        else:
            print(f"❌ Embedding Model: Unexpected output shape")
            return False
            
    except ImportError:
        print("❌ Embedding Model: sentence-transformers not installed")
        print("   Try: pip install sentence-transformers")
        return False
    except Exception as e:
        print(f"❌ Embedding Model: {e}")
        return False

def estimate_resources_m1(codebase_size_mb):
    """Estimate resources for M1 Mac."""
    # M1 specific estimates (more efficient than x86)
    lines_per_mb = 28000  # Slightly higher estimate
    functions_per_1000_lines = 15
    
    estimated_lines = codebase_size_mb * lines_per_mb
    estimated_functions = int((estimated_lines / 1000) * functions_per_1000_lines)
    
    # Storage estimates (M1 optimized)
    vector_storage_mb = (estimated_functions * 1.5) / 1024
    graph_storage_mb = (estimated_functions * 0.12) / 1024  # Neo4j more efficient on ARM
    
    # Processing time (M1 is faster)
    processing_time_minutes = max(1.5, codebase_size_mb / 15)  # 15MB per minute on M1
    
    print(f"\n📊 Resource Estimates for {codebase_size_mb}MB codebase (M1 Mac):")
    print(f"   Lines of code: ~{estimated_lines:,}")
    print(f"   Functions: ~{estimated_functions:,}")
    print(f"   Vector storage: ~{vector_storage_mb:.1f}MB")
    print(f"   Graph storage: ~{graph_storage_mb:.1f}MB")
    print(f"   Total storage: ~{vector_storage_mb + graph_storage_mb:.1f}MB")
    print(f"   Processing time: ~{processing_time_minutes:.1f} minutes")
    print(f"   Memory needed: ~{max(400, codebase_size_mb * 6):.0f}MB")

def create_test_codebase():
    """Create a small test codebase for demo."""
    test_dir = Path("test_codebase")
    test_dir.mkdir(exist_ok=True)
    
    # Create test Python files
    (test_dir / "main.py").write_text('''
def main():
    """Main function that starts the application."""
    auth = AuthHandler()
    result = auth.authenticate_user("admin")
    return result

class AuthHandler:
    """Handles user authentication."""
    
    def authenticate_user(self, username: str) -> bool:
        """Authenticate a user by username."""
        return username == "admin"
    
    def logout_user(self):
        """Log out the current user."""
        pass
''')
    
    (test_dir / "utils.py").write_text('''
import json
from typing import Dict, Any

def load_config(filepath: str) -> Dict[str, Any]:
    """Load configuration from JSON file."""
    with open(filepath, 'r') as f:
        return json.load(f)

def save_config(config: Dict[str, Any], filepath: str):
    """Save configuration to JSON file."""
    with open(filepath, 'w') as f:
        json.dump(config, f, indent=2)

class ConfigManager:
    """Manages application configuration."""
    
    def __init__(self, config_path: str):
        self.config_path = config_path
        self.config = load_config(config_path)
    
    def get_setting(self, key: str):
        """Get a configuration setting."""
        return self.config.get(key)
''')
    
    print(f"✅ Test codebase created at: {test_dir.absolute()}")
    return str(test_dir.absolute())

if __name__ == "__main__":
    print("🧪 Testing Graph + Vector RAG Setup on macOS")
    print("=" * 50)
    
    # System info
    get_system_info()
    print()
    
    # Test components
    docker_ok = test_docker_containers()
    print()
    qdrant_ok = test_qdrant()
    print()
    neo4j_ok = test_neo4j()
    print()
    embedding_ok = test_embedding_model()
    print()
    
    # Summary
    print("📋 Setup Status:")
    print(f"   Docker: {'✅' if docker_ok else '❌'}")
    print(f"   Qdrant: {'✅' if qdrant_ok else '❌'}")
    print(f"   Neo4j: {'✅' if neo4j_ok else '❌'}")
    print(f"   Embeddings: {'✅' if embedding_ok else '❌'}")
    
    all_ready = all([docker_ok, qdrant_ok, neo4j_ok, embedding_ok])
    
    if all_ready:
        print("\n🎉 All systems ready!")
        
        # Create test codebase
        test_path = create_test_codebase()
        
        print("\n🚀 Quick start commands:")
        print("1. Test with small codebase:")
        print('   python -c "from utopia_indexer.config import GraphVectorConfig; from utopia_indexer.indexers.hybrid import GraphVectorHybridIndexer; indexer = GraphVectorHybridIndexer(GraphVectorConfig()); indexer.index_codebase(\'test_codebase\')"')
        print()
        print("2. Index your actual codebase:")
        print('   python -c "from utopia_indexer.config import GraphVectorConfig; from utopia_indexer.indexers.hybrid import GraphVectorHybridIndexer; indexer = GraphVectorHybridIndexer(GraphVectorConfig()); indexer.index_codebase(\'/path/to/your/code\')"')
        print()
        print("3. Run searches:")
        print("   results = indexer.hybrid_search_with_graph('authentication functions')")
        
        # Resource estimation for 65MB codebase
        estimate_resources_m1(65.0)
        
    else:
        print("\n⚠️ Some components need attention:")
        if not docker_ok:
            print("   • Ensure Docker Desktop is running")
            print("   • Start containers: docker-compose up -d")
        if not qdrant_ok:
            print("   • Check Qdrant logs: docker logs qdrant-code")
        if not neo4j_ok:
            print("   • Check Neo4j logs: docker logs neo4j-code")
        if not embedding_ok:
            print("   • Reinstall packages: pip install -r requirements.txt")
        
        sys.exit(1)
