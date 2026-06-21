import os
import uuid
import asyncio
from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv

# Import our ingestion and query modules
from ingest import download_audio, normalize_audio, transcribe_audio, chunk_transcript, index_in_qdrant
from query import query_rag

# Load environment variables
load_dotenv()

app = FastAPI(title="Podcast RAG API")

# In-memory store for background job statuses
jobs = {}

class IngestRequest(BaseModel):
    url: str

class QueryRequest(BaseModel):
    query: str

def run_ingestion_task(job_id: str, url: str):
    """Synchronous worker function that executes in a background thread."""
    try:
        jobs[job_id] = {"status": "processing", "message": "Downloading audio stream..."}
        raw_audio_path, video_id, video_title = download_audio(url)
        
        jobs[job_id] = {"status": "processing", "message": f"Normalizing audio: {video_title}..."}
        processed_audio_path = f"./data/processed/{video_id}.wav"
        normalize_audio(raw_audio_path, processed_audio_path)
        
        jobs[job_id] = {"status": "processing", "message": "Transcribing audio locally using Whisper..."}
        segments = transcribe_audio(processed_audio_path)
        
        jobs[job_id] = {"status": "processing", "message": "Applying time-grounded chunking..."}
        chunks = chunk_transcript(segments)
        
        jobs[job_id] = {"status": "processing", "message": "Indexing chunks in Qdrant..."}
        index_in_qdrant(video_id, video_title, chunks)
        
        # Cleanup raw audio to save disk space
        if os.path.exists(raw_audio_path):
            os.remove(raw_audio_path)
            
        jobs[job_id] = {
            "status": "completed",
            "message": f"Successfully ingested: {video_title}",
            "video_id": video_id,
            "video_title": video_title
        }
        print(f"[+] Job {job_id} completed successfully.")
    except Exception as e:
        print(f"[!] Job {job_id} failed: {e}")
        jobs[job_id] = {"status": "failed", "message": f"Ingestion failed: {str(e)}"}

@app.post("/api/ingest")
def start_ingestion(request: IngestRequest, background_tasks: BackgroundTasks):
    """Enqueues a YouTube video for ingestion in a background task."""
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="YouTube URL is required")
        
    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "queued", "message": "Job added to queue..."}
    
    # Run the CPU-heavy task in a background worker thread
    background_tasks.add_task(run_ingestion_task, job_id, url)
    
    return {"job_id": job_id}

@app.get("/api/ingest/status/{job_id}")
def get_ingestion_status(job_id: str):
    """Checks the progress of a background ingestion job."""
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    return jobs[job_id]

@app.post("/api/query")
def run_query(request: QueryRequest):
    """Executes search and returns the AI generated response."""
    query_text = request.query.strip()
    if not query_text:
        raise HTTPException(status_code=400, detail="Query is required")
        
    result = query_rag(query_text)
    return result

# Serve static files (HTML/CSS/JS) with root fallbacks for flat Hugging Face uploads
@app.get("/static/style.css")
def serve_css():
    if os.path.exists("static/style.css"):
        return FileResponse("static/style.css")
    elif os.path.exists("style.css"):
        return FileResponse("style.css")
    raise HTTPException(status_code=404, detail="CSS not found")

@app.get("/static/main.js")
def serve_js():
    if os.path.exists("static/main.js"):
        return FileResponse("static/main.js")
    elif os.path.exists("main.js"):
        return FileResponse("main.js")
    raise HTTPException(status_code=404, detail="JS not found")

@app.get("/")
def read_root():
    """Serves the main landing page of the RAG application."""
    if os.path.exists("static/index.html"):
        return FileResponse("static/index.html")
    elif os.path.exists("index.html"):
        return FileResponse("index.html")
    return {"message": "Podcast RAG Backend is running. index.html is missing."}
