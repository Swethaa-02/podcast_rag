// Global application state
let player = null;
let currentVideoId = null;
let activePollingInterval = null;

// DOM Elements
const youtubeUrlInput = document.getElementById('youtube-url-input');
const ingestBtn = document.getElementById('ingest-btn');
const progressBanner = document.getElementById('progress-banner');
const progressMessage = document.getElementById('progress-message');
const progressBarFill = document.getElementById('progress-bar-fill');
const cancelProgressBtn = document.getElementById('cancel-progress-btn');
const videoTitleHeader = document.getElementById('video-title-header');
const playerPlaceholder = document.getElementById('player-placeholder');
const chatHistory = document.getElementById('chat-history');
const chatInput = document.getElementById('chat-input');
const searchBtn = document.getElementById('search-btn');

// --- YouTube IFrame API Initialization ---
// The YouTube API calls this function automatically when it's loaded
window.onYouTubeIframeAPIReady = function() {
    console.log('[*] YouTube Iframe API ready.');
};

function initYouTubePlayer(videoId, startSeconds = 0) {
    if (player) {
        player.destroy();
    }
    
    playerPlaceholder.classList.add('hidden');
    
    player = new YT.Player('youtube-player', {
        height: '100%',
        width: '100%',
        videoId: videoId,
        playerVars: {
            'autoplay': 1,
            'controls': 1,
            'rel': 0,
            'start': startSeconds
        },
        events: {
            'onReady': onPlayerReady,
            'onError': onPlayerError
        }
    });
}

function onPlayerReady(event) {
    console.log('[*] Player is ready to stream.');
}

function onPlayerError(event) {
    console.error('[!] YouTube Player error:', event.data);
}

// Global scope helper for citation link onClick events
window.seekToPlayer = function(event, seconds) {
    event.preventDefault();
    if (player && typeof player.seekTo === 'function') {
        player.seekTo(seconds, true);
        player.playVideo();
    } else {
        console.warn('[!] Player not initialized or seekTo not available. Attempting to initialize...');
        if (currentVideoId) {
            initYouTubePlayer(currentVideoId, seconds);
        }
    }
};

// Helper: Extract Video ID from YouTube URL
function extractVideoId(url) {
    const regExp = /^.*(youtu.be\/|v\/|u\/\w\/|embed\/|watch\?v=|\&v=)([^#\&\?]*).*/;
    const match = url.match(regExp);
    return (match && match[2].length === 11) ? match[2] : null;
}

// --- Ingestion Flow ---
ingestBtn.addEventListener('click', startIngestion);
youtubeUrlInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') startIngestion();
});

async function startIngestion() {
    const url = youtubeUrlInput.value.trim();
    if (!url) {
        alert('Please paste a valid YouTube URL first.');
        return;
    }
    
    const parsedId = extractVideoId(url);
    if (!parsedId) {
        alert('Invalid YouTube URL format.');
        return;
    }

    try {
        ingestBtn.disabled = true;
        ingestBtn.innerHTML = 'Starting <i class="fa-solid fa-spinner fa-spin"></i>';
        
        const response = await fetch('/api/ingest', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url: url })
        });
        
        if (!response.ok) {
            throw new Error(`Server returned HTTP ${response.status}`);
        }
        
        const data = await response.json();
        const jobId = data.job_id;
        
        // Show progress UI and start polling status
        progressBanner.classList.remove('hidden');
        youtubeUrlInput.value = '';
        pollJobStatus(jobId);
        
    } catch (err) {
        alert(`Failed to start ingestion: ${err.message}`);
        ingestBtn.disabled = false;
        ingestBtn.innerHTML = 'Ingest Episode <i class="fa-solid fa-cloud-arrow-down"></i>';
    }
}

function pollJobStatus(jobId) {
    if (activePollingInterval) {
        clearInterval(activePollingInterval);
    }
    
    let progressPercent = 5;
    progressBarFill.style.width = `${progressPercent}%`;
    
    activePollingInterval = setInterval(async () => {
        try {
            const response = await fetch(`/api/ingest/status/${jobId}`);
            if (!response.ok) return;
            
            const job = await response.json();
            progressMessage.innerText = job.message;
            
            // Fake progression stages for visual feedback
            if (job.status === 'processing') {
                if (job.message.includes('Downloading')) progressPercent = 20;
                else if (job.message.includes('Normalizing')) progressPercent = 40;
                else if (job.message.includes('Transcribing')) progressPercent = 70;
                else if (job.message.includes('Chunking')) progressPercent = 85;
                else if (job.message.includes('Indexing')) progressPercent = 95;
                progressBarFill.style.width = `${progressPercent}%`;
            }
            
            if (job.status === 'completed') {
                clearInterval(activePollingInterval);
                activePollingInterval = null;
                progressBarFill.style.width = '100%';
                
                // Success updates
                setTimeout(() => {
                    progressBanner.classList.add('hidden');
                    ingestBtn.disabled = false;
                    ingestBtn.innerHTML = 'Ingest Episode <i class="fa-solid fa-cloud-arrow-down"></i>';
                }, 1000);
                
                // Load newly ingested video
                currentVideoId = job.video_id;
                videoTitleHeader.innerText = job.video_title;
                initYouTubePlayer(job.video_id);
                
                addBotMessage(`Successfully loaded and indexed **${job.video_title}**. You can now ask questions about this video!`);
                
            } else if (job.status === 'failed') {
                clearInterval(activePollingInterval);
                activePollingInterval = null;
                progressBanner.classList.add('hidden');
                ingestBtn.disabled = false;
                ingestBtn.innerHTML = 'Ingest Episode <i class="fa-solid fa-cloud-arrow-down"></i>';
                
                alert(`Ingestion Error: ${job.message}`);
            }
            
        } catch (err) {
            console.error('Error polling job status:', err);
        }
    }, 2000);
}

cancelProgressBtn.addEventListener('click', () => {
    if (activePollingInterval) {
        clearInterval(activePollingInterval);
        activePollingInterval = null;
    }
    progressBanner.classList.add('hidden');
    ingestBtn.disabled = false;
    ingestBtn.innerHTML = 'Ingest Episode <i class="fa-solid fa-cloud-arrow-down"></i>';
});


// --- Chat/RAG Query Flow ---
searchBtn.addEventListener('click', submitQuery);
chatInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') submitQuery();
});

async function submitQuery() {
    const query = chatInput.value.trim();
    if (!query) return;
    
    // Add user message to chat UI
    addUserMessage(query);
    chatInput.value = '';
    
    // Add loading indicator message
    const loadingMessageId = addLoadingMessage();
    
    try {
        const response = await fetch('/api/query', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: query })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP Error ${response.status}`);
        }
        
        const data = await response.json();
        removeMessage(loadingMessageId);
        
        if (data.error) {
            addBotMessage(data.error);
            return;
        }

        // Render response
        addBotMessage(data.answer);
        
        // Auto-load video player if matching segments exist and no video is playing
        if (data.segments && data.segments.length > 0) {
            const topMatch = data.segments[0];
            if (!currentVideoId || currentVideoId !== topMatch.video_id) {
                currentVideoId = topMatch.video_id;
                videoTitleHeader.innerText = topMatch.video_title;
                initYouTubePlayer(topMatch.video_id, Math.max(0, Math.floor(topMatch.start_time) - 2));
            }
        }
        
    } catch (err) {
        removeMessage(loadingMessageId);
        addBotMessage(`Sorry, I encountered an error while searching: ${err.message}`);
    }
}

// --- Chat UI Rendering Helpers ---
function addUserMessage(text) {
    const msg = document.createElement('div');
    msg.className = 'chat-message user';
    msg.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-user"></i></div>
        <div class="message-content">
            <p>${escapeHtml(text)}</p>
        </div>
    `;
    chatHistory.appendChild(msg);
    chatHistory.scrollTop = chatHistory.scrollHeight;
}

function addBotMessage(markdownText) {
    const msg = document.createElement('div');
    msg.className = 'chat-message assistant';
    msg.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-robot"></i></div>
        <div class="message-content">
            ${parseMarkdownAndCitations(markdownText)}
        </div>
    `;
    chatHistory.appendChild(msg);
    chatHistory.scrollTop = chatHistory.scrollHeight;
}

function addLoadingMessage() {
    const id = 'loading-' + Date.now();
    const msg = document.createElement('div');
    msg.className = 'chat-message assistant';
    msg.id = id;
    msg.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-robot"></i></div>
        <div class="message-content">
            <div class="spinner" style="width: 16px; height: 16px; border-width: 2px;"></div>
        </div>
    `;
    chatHistory.appendChild(msg);
    chatHistory.scrollTop = chatHistory.scrollHeight;
    return id;
}

function removeMessage(id) {
    const element = document.getElementById(id);
    if (element) {
        element.remove();
    }
}

function escapeHtml(text) {
    const map = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    };
    return text.replace(/[&<>"']/g, function(m) { return map[m]; });
}

function parseMarkdownAndCitations(text) {
    let html = escapeHtml(text);

    // Replace bold formatting: **bold**
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

    // Replace bullet points: * point
    html = html.replace(/^\*\s+(.*?)$/gm, '<li>$1</li>');
    html = html.replace(/(<li>.*?<\/li>)/gs, '<ul>$1</ul>');
    html = html.replace(/<\/ul>\s*<ul>/g, ''); // deduplicate list blocks

    // Parse citation markdown links: [Title @ HH:MM:SS](url&t=Xs)
    // Note: Since we escape HTML first, "&t=" becomes "&amp;t=" in the regex
    const citationRegex = /\[(.*?)\]\((https:\/\/www\.youtube\.com\/watch\?v=[a-zA-Z0-9_-]{11})&amp;t=(\d+)s?\)/g;
    html = html.replace(citationRegex, (match, title, baseUrl, seconds) => {
        return `<a href="#" class="citation-link" data-seconds="${seconds}" onclick="seekToPlayer(event, ${seconds})"><i class="fa-solid fa-circle-play"></i> ${title}</a>`;
    });

    // Replace line breaks with HTML line breaks
    html = html.replace(/\n/g, '<br>');

    return html;
}
