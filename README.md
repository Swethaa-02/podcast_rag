# Podcast & Lecture RAG Project Starter
Web Link : https://swetha02-podcast-rag.hf.space/

This directory contains the initial boilerplate code to get your timestamp-grounded RAG application running.

## Project Structure
- `requirements.txt`: Python package dependencies.
- `ingest.py`: Core ingestion pipeline (Download -> Normalize -> Transcribe -> Chunk -> Index).
- `.env.example`: Template for environment variables.

---

## Getting Started: Step-by-Step

### Step 1: Set this directory as your active workspace
Open your editor (VS Code or cursor shell) and open this folder:
`C:\Users\sweth\.gemini\antigravity\scratch\podcast-rag`

### Step 2: Install Python Dependencies
Create a virtual environment and install the required libraries:
```bash
python -m venv venv
# On Windows:
.\venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
```

### Step 3: Run Qdrant Vector Database (No Docker Required!)
By default, the ingestion script will run Qdrant in **local-disk mode** (it stores vector database files directly in a folder `data/qdrant_local/` on your computer). You don't need to install anything!

*(Optional)* If you have Docker installed and want to run Qdrant as a standalone server:
```bash
docker run -p 6333:6333 -v qdrant_storage:/qdrant/storage qdrant/qdrant
```

### Step 4: Configure your Environment
Create a `.env` file in this directory and add your free Gemini API key:
```env
GEMINI_API_KEY=your_free_gemini_api_key_here

# Leave QDRANT_URL commented out to use zero-dependency local disk mode:
# QDRANT_URL=http://localhost:6333
```

### Step 5: Test the Ingestion Pipeline
To ingest your first video, run the script with a YouTube URL:
```bash
python ingest.py "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
```
This will download, normalize, transcribe (locally using Whisper), and index (locally using SentenceTransformers) the video chunks into a local on-disk folder (`data/qdrant_local/`).

### Step 6: Ask Questions (RAG)
To query the database and generate a timestamp-grounded answer:
```bash
python query.py "What does the speaker say about Hooks?"
```
*(This retrieves the relevant segments and uses the free Gemini 1.5 Flash model to compile the final answer with clickable YouTube start-time links!)*
