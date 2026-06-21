import os
import sys
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer
import google.generativeai as genai

# Load environment variables
load_dotenv()

# Import the shared database client initializer and collection name
from db import get_qdrant_client, COLLECTION_NAME

def format_time(seconds: float) -> str:
    """Converts seconds to HH:MM:SS format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"

def query_rag(query: str):
    """Retrieves relevant transcript chunks and generates a response using Gemini."""
    
    # Initialize the local database client
    client = get_qdrant_client()
    
    # 1. Check if the database collection exists
    collections = client.get_collections().collections
    if not any(c.name == COLLECTION_NAME for c in collections):
        return {
            "error": f"Collection '{COLLECTION_NAME}' not found. Please ingest a video first.",
            "answer": "No database found. Please paste a YouTube link above to ingest it.",
            "segments": []
        }

    # 2. Embed the user's query locally
    print("[*] Embedding query locally...")
    embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    query_vector = embedding_model.encode(query).tolist()

    # 3. Retrieve top matches from Qdrant
    print("[*] Querying local Qdrant database...")
    response = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=5
    )
    search_results = response.points

    if not search_results:
        return {
            "answer": "No matching segments were found in the database. Try asking about a different topic, or ingest a relevant video first.",
            "segments": []
        }

    # 4. Construct context for the LLM
    context_str = ""
    segments_list = []
    print(f"\n[+] Found {len(search_results)} matching segments:")
    for idx, hit in enumerate(search_results):
        payload = hit.payload
        start_seconds = int(payload['start_time'])
        time_str = format_time(payload['start_time'])
        
        # Display the sources in terminal
        print(f"  {idx+1}. '{payload['video_title']}' at {time_str} (Score: {hit.score:.4f})")
        
        context_str += f"[{idx+1}] Video: '{payload['video_title']}'\n"
        context_str += f"Timestamp: {time_str} (Starts at {start_seconds}s)\n"
        context_str += f"Transcript segment: \"{payload['text']}\"\n"
        context_str += f"URL: {payload['video_url']}&t={start_seconds}s\n\n"

        segments_list.append({
            "video_title": payload["video_title"],
            "video_id": payload["video_id"],
            "start_time": payload["start_time"],
            "end_time": payload["end_time"],
            "text": payload["text"],
            "score": float(hit.score),
            "url": f"{payload['video_url']}&t={start_seconds}s"
        })

    # 5. Check for Gemini API key
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not gemini_key:
        return {
            "answer": "Error: GEMINI_API_KEY is missing from the .env file. Please add your key to generate a smart AI summary. Showing matching segments below.",
            "segments": segments_list
        }

    # 6. Generate answer using Gemini
    print("[*] Generating grounded response via Gemini API (Free Tier)...")
    genai.configure(api_key=gemini_key)
    
    system_instruction = (
        "You are a helpful assistant answering user questions based strictly on the provided video transcript segments.\n"
        "For every claim or piece of information you write, you MUST cite the source segment.\n"
        "Create a markdown link referencing the source video with the exact start time parameter.\n"
        "Format the link exactly as: [Video Title @ HH:MM:SS](video_url&t=Xs) where Xs is the start time in seconds (e.g. &t=125s).\n"
        "If the context doesn't contain the answer, state that you cannot answer based on the provided material."
    )
    
    prompt = f"Context segments:\n{context_str}\n\nQuestion: {query}\n\nAnswer:"
    
    try:
        model = genai.GenerativeModel(
            model_name='gemini-3.5-flash',
            system_instruction=system_instruction
        )
        response = model.generate_content(prompt)
        return {
            "answer": response.text,
            "segments": segments_list
        }
    except Exception as e:
        print(f"[!] Error generating content from Gemini API: {e}")
        return {
            "answer": f"Error generating summary from Gemini: {str(e)}",
            "segments": segments_list
        }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python query.py \"your question here\"")
        sys.exit(1)
        
    user_query = sys.argv[1]
    res = query_rag(user_query)
    if "answer" in res:
        print("\n=== AI Answer ===")
        print(res["answer"])
