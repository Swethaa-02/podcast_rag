import os
import sys
import uuid
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sentence_transformers import SentenceTransformer
import yt_dlp
import ffmpeg
from faster_whisper import WhisperModel

# Import the shared database client initializer and collection name
from db import get_qdrant_client, COLLECTION_NAME

def download_audio(youtube_url: str, output_dir: str = "./data/raw") -> str:
    """Downloads audio from YouTube and returns the path to the downloaded file."""
    print(f"[*] Downloading audio from {youtube_url}...")
    os.makedirs(output_dir, exist_ok=True)
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': os.path.join(output_dir, '%(id)s.%(ext)s'),
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'wav',
            'preferredquality': '192',
        }],
        'quiet': True,
        'source_address': '0.0.0.0',  # Force IPv4 to prevent YouTube IPv6 blocking/rate limits
        'nocheckcertificate': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(youtube_url, download=True)
        video_id = info['id']
        video_title = info.get('title', 'Unknown Episode')
        return os.path.join(output_dir, f"{video_id}.wav"), video_id, video_title

def normalize_audio(input_path: str, output_path: str = "./data/processed/temp.wav") -> str:
    """Converts audio to 16kHz, mono, 16-bit WAV (ideal for Whisper)."""
    print(f"[*] Normalizing audio: {input_path} -> {output_path}...")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    try:
        (
            ffmpeg
            .input(input_path)
            .output(output_path, ar='16000', ac='1', acodec='pcm_s16le')
            .overwrite_output()
            .run(quiet=True)
        )
        return output_path
    except ffmpeg.Error as e:
        print(f"[!] FFmpeg error: {e.stderr.decode()}", file=sys.stderr)
        raise e

def transcribe_audio(audio_path: str) -> list:
    """Transcribes audio locally using faster-whisper."""
    print("[*] Transcribing audio locally...")
    # Load a small model for fast/local execution
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, info = model.transcribe(audio_path, beam_size=5)
    return [
        {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
        for s in segments
    ]

def chunk_transcript(segments: list, chunk_duration_sec: float = 60.0, overlap_sec: float = 15.0) -> list:
    """Groups transcription segments into overlapping time windows."""
    print(f"[*] Chunking transcript into {chunk_duration_sec}s windows with {overlap_sec}s overlap...")
    chunks = []
    current_chunk_segments = []
    
    i = 0
    while i < len(segments):
        seg = segments[i]
        current_chunk_segments.append(seg)
        
        start_time = current_chunk_segments[0]["start"]
        end_time = seg["end"]
        
        # Check if we reached the duration threshold
        if (end_time - start_time) >= chunk_duration_sec:
            chunk_text = " ".join([s["text"] for s in current_chunk_segments])
            chunks.append({
                "start": start_time,
                "end": end_time,
                "text": chunk_text
            })
            
            # If this is the last segment, we are finished
            if i == len(segments) - 1:
                break
                
            # Slide window back for overlap
            overlap_target = end_time - overlap_sec
            next_start_idx = i
            for idx in range(len(current_chunk_segments)):
                if current_chunk_segments[idx]["start"] >= overlap_target:
                    next_start_idx = i - (len(current_chunk_segments) - 1 - idx)
                    break
            
            current_chunk_segments = []
            if next_start_idx == i:
                i += 1
            else:
                i = next_start_idx
                
        # If we reached the end of the segments without hitting the duration, output final chunk and stop
        elif i == len(segments) - 1:
            chunk_text = " ".join([s["text"] for s in current_chunk_segments])
            chunks.append({
                "start": start_time,
                "end": end_time,
                "text": chunk_text
            })
            break
        else:
            i += 1
            
    return chunks

def index_in_qdrant(video_id: str, video_title: str, chunks: list):
    """Embeds chunks and index them in Qdrant Vector Database using local SentenceTransformer."""
    print(f"[*] Indexing {len(chunks)} chunks in Qdrant collection '{COLLECTION_NAME}'...")
    
    # Initialize the local database client
    qdrant_client = get_qdrant_client()
    
    # Initialize the local embedding model (free, downloads automatically)
    model = SentenceTransformer("all-MiniLM-L6-v2")
    
    # Check/Create Qdrant Collection (MiniLM embedding size is 384)
    collections = qdrant_client.get_collections().collections
    if not any(c.name == COLLECTION_NAME for c in collections):
        qdrant_client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=384, distance=Distance.COSINE)
        )
        
    # Batch encode texts for faster processing
    texts = [chunk["text"] for chunk in chunks]
    embeddings = model.encode(texts)
    
    points = []
    for idx, chunk in enumerate(chunks):
        # Generate a deterministic UUID based on video_id and chunk index
        point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{video_id}-{idx}"))
        points.append(
            PointStruct(
                id=point_id,
                vector=embeddings[idx].tolist(),
                payload={
                    "video_id": video_id,
                    "video_title": video_title,
                    "text": chunk["text"],
                    "start_time": chunk["start"],
                    "end_time": chunk["end"],
                    "video_url": f"https://www.youtube.com/watch?v={video_id}"
                }
            )
        )
        
    qdrant_client.upsert(collection_name=COLLECTION_NAME, points=points)
    print("[+] Indexing complete!")

def run_pipeline(youtube_url: str):
    """Executes the complete ingestion pipeline."""
    # 1. Download
    raw_audio_path, video_id, video_title = download_audio(youtube_url)
    
    # 2. Normalize
    processed_audio_path = f"./data/processed/{video_id}.wav"
    normalize_audio(raw_audio_path, processed_audio_path)
    
    # 3. Transcribe
    segments = transcribe_audio(processed_audio_path)
    
    # 4. Chunk
    chunks = chunk_transcript(segments)
    
    # 5. Index
    index_in_qdrant(video_id, video_title, chunks)
    
    # Cleanup raw/processed wavs if space is tight, or keep them for reference
    print("[+] Pipeline finished successfully!")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python ingest.py <youtube_url>")
        sys.exit(1)
        
    url = sys.argv[1]
    run_pipeline(url)
