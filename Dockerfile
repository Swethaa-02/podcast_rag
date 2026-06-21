# Use an official lightweight Python image
FROM python:3.11-slim

# Install system dependencies (FFmpeg is required for audio processing)
RUN apt-get update && apt-get install -y \
    ffmpeg \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Set up working directory inside the container
WORKDIR /code

# Copy the requirements file first to leverage Docker cache
COPY ./requirements.txt /code/requirements.txt
RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

# Copy all application files to the container
COPY . /code

# Create necessary directories and set permissions
RUN mkdir -p /code/data/raw /code/data/processed /code/data/qdrant_local && chmod -R 777 /code/data

# Hugging Face Spaces runs on port 7860 by default
EXPOSE 7860

# Start the FastAPI application
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]
