import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient

# Load environment variables
load_dotenv()

# Global singleton client reference
_client = None

def get_qdrant_client():
    """Lazy initializer for Qdrant client to prevent multi-process database locks on server reload."""
    global _client
    if _client is None:
        qdrant_url = os.getenv("QDRANT_URL")
        if qdrant_url:
            print(f"[*] Connecting to Qdrant server at {qdrant_url}")
            _client = QdrantClient(url=qdrant_url)
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            db_path = os.path.join(base_dir, "data", "qdrant_local")
            print(f"[*] QDRANT_URL not set. Running in local on-disk mode (storing in {db_path})")
            _client = QdrantClient(path=db_path)
    return _client

COLLECTION_NAME = "podcast_episodes"
