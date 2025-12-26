// CommConnect Frontend Application

// DOM Elements
const sendBtn = document.getElementById('send-btn');
const receiveBtn = document.getElementById('receive-btn');
const sendModal = document.getElementById('send-modal');
const receiveModal = document.getElementById('receive-modal');
const closeModalBtn = document.getElementById('close-modal');
const closeReceiveModalBtn = document.getElementById('close-receive-modal');
const messageInput = document.getElementById('message-input');
const charCount = document.getElementById('char-count');
const prepareBroadcastBtn = document.getElementById('prepare-broadcast-btn');
const statusMessage = document.getElementById('status-message');
const audioPlayer = document.getElementById('audio-player');
const audioElement = document.getElementById('audio-element');
const audioInfo = document.getElementById('audio-info');
const advancedToggle = document.getElementById('advanced-toggle');
const advancedContent = document.getElementById('advanced-content');
const messagesList = document.getElementById('messages-list');
const recentMessages = document.getElementById('recent-messages');
const availableMessagesList = document.getElementById('available-messages-list');
const decodeStatus = document.getElementById('decode-status');
const decodedMessage = document.getElementById('decoded-message');

// Mic controls
const micStartBtn = document.getElementById('mic-start-btn');
const micStopBtn = document.getElementById('mic-stop-btn');

// Advanced settings
const fecSymbolsInput = document.getElementById('fec-symbols');
const bitDurationInput = document.getElementById('bit-duration');
const chunkGapInput = document.getElementById('chunk-gap');

// State
let currentAudioFile = null;

// Mic recording state
let micStream = null;
let micAudioContext = null;
let micSource = null;
let micProcessor = null;
let micBuffers = [];
let micSampleRate = 44100;

// Event Listeners
sendBtn.addEventListener('click', openSendModal);
receiveBtn.addEventListener('click', openReceiveModal);
closeModalBtn.addEventListener('click', closeSendModal);
closeReceiveModalBtn.addEventListener('click', closeReceiveModal);
messageInput.addEventListener('input', updateCharCount);
prepareBroadcastBtn.addEventListener('click', processMesage);
advancedToggle.addEventListener('click', toggleAdvancedSettings);

if (micStartBtn && micStopBtn) {
    micStartBtn.addEventListener('click', startMicRecording);
    micStopBtn.addEventListener('click', stopMicRecordingAndDecode);
}

// Close modal when clicking outside
sendModal.addEventListener('click', (e) => {
    if (e.target === sendModal) {
        closeSendModal();
    }
});

receiveModal.addEventListener('click', (e) => {
    if (e.target === receiveModal) {
        closeReceiveModal();
    }
});

// Initialize
loadRecentMessages();

// Functions
function openSendModal() {
    sendModal.classList.add('active');
    messageInput.focus();
}

function closeSendModal() {
    sendModal.classList.remove('active');
    resetForm();
}

function openReceiveModal() {
    receiveModal.classList.add('active');
    loadAvailableMessages();
}

function closeReceiveModal() {
    receiveModal.classList.remove('active');
    decodeStatus.className = 'decode-status';
    decodeStatus.textContent = '';
    decodedMessage.textContent = '';
}

function updateCharCount() {
    const count = messageInput.value.length;
    charCount.textContent = count;
    
    if (count > 450) {
        charCount.style.color = 'var(--warning)';
    } else {
        charCount.style.color = 'var(--primary-blue)';
    }
}

function toggleAdvancedSettings() {
    advancedToggle.classList.toggle('active');
    advancedContent.classList.toggle('active');
}

function resetForm() {
    messageInput.value = '';
    charCount.textContent = '0';
    statusMessage.className = 'status-message';
    statusMessage.textContent = '';
    audioPlayer.classList.remove('active');
    audioElement.src = '';
    audioInfo.innerHTML = '';
    currentAudioFile = null;
}

function showStatus(message, type = 'processing') {
    statusMessage.className = `status-message ${type}`;
    statusMessage.innerHTML = message;
}

async function processMesage() {
    const message = messageInput.value.trim();
    
    if (!message) {
        showStatus('Please enter a message to transmit', 'error');
        return;
    }
    
    // Get settings
    const fecSymbols = parseInt(fecSymbolsInput.value);
    const bitDuration = parseFloat(bitDurationInput.value) / 1000; // Convert ms to seconds
    const interChunkGap = parseFloat(chunkGapInput.value) / 1000; // Convert ms to seconds
    
    // Show processing status
    showStatus('<div class="spinner"></div> Processing message and generating audio...', 'processing');
    prepareBroadcastBtn.disabled = true;
    
    try {
        const response = await fetch('/api/process-message', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                message: message,
                fec_symbols: fecSymbols,
                bit_duration: bitDuration,
                inter_chunk_gap: interChunkGap
            })
        });
        
        const data = await response.json();
        
        if (data.success) {
            currentAudioFile = data.filename;
            
            // Show success message
            showStatus(`✅ Audio generated successfully! Duration: ${data.duration.toFixed(2)}s`, 'success');
            
            // Load audio player
            audioElement.src = `/api/audio/${data.filename}`;
            audioInfo.innerHTML = `
                <div class="audio-info-item">
                    <strong>Message Length:</strong> ${data.info.message_length} characters
                </div>
                <div class="audio-info-item">
                    <strong>Chunks:</strong> ${data.info.chunks}
                </div>
                <div class="audio-info-item">
                    <strong>Duration:</strong> ${data.info.audio_duration.toFixed(2)} seconds
                </div>
                <div class="audio-info-item">
                    <strong>Sample Rate:</strong> ${data.info.sample_rate} Hz
                </div>
                <div class="audio-info-item">
                    <strong>Total Samples:</strong> ${data.info.total_samples.toLocaleString()}
                </div>
            `;
            audioPlayer.classList.add('active');
            
            // Reload recent messages
            await loadRecentMessages();
            
        } else {
            showStatus(`❌ Error: ${data.error}`, 'error');
        }
        
    } catch (error) {
        console.error('Error processing message:', error);
        showStatus(`❌ Error: ${error.message}`, 'error');
    } finally {
        prepareBroadcastBtn.disabled = false;
    }
}

async function loadRecentMessages() {
    try {
        const response = await fetch('/api/messages');
        const data = await response.json();
        
        if (data.success && data.messages.length > 0) {
            recentMessages.style.display = 'block';
            
            messagesList.innerHTML = data.messages.slice(0, 5).map(msg => `
                <div class="message-item">
                    <span class="message-name">📁 ${msg.filename}</span>
                    <span class="message-date">${msg.created}</span>
                    <button class="message-play" onclick="playMessage('${msg.filename}')">
                        ▶ Play
                    </button>
                </div>
            `).join('');
        } else {
            recentMessages.style.display = 'none';
        }
    } catch (error) {
        console.error('Error loading recent messages:', error);
    }
}

async function loadAvailableMessages() {
    try {
        const response = await fetch('/api/messages');
        const data = await response.json();
        
        if (data.success && data.messages.length > 0) {
            availableMessagesList.innerHTML = data.messages.map(msg => `
                <div class="available-message-item">
                    <div class="available-message-info">
                        <span class="available-message-name">📁 ${msg.filename}</span>
                        <span class="available-message-date">${msg.created}</span>
                    </div>
                    <button class="btn-decode" onclick="decodeMessage('${msg.filename}')">
                        🔓 Decode
                    </button>
                </div>
            `).join('');
        } else {
            availableMessagesList.innerHTML = '<p class="no-messages">No audio files found in sender output folder.</p>';
        }
    } catch (error) {
        console.error('Error loading available messages:', error);
        availableMessagesList.innerHTML = '<p class="error-message">Error loading messages.</p>';
    }
}

function floatTo16BitPCM(output, input) {
    for (let i = 0; i < input.length; i++) {
        let s = Math.max(-1, Math.min(1, input[i]));
        output.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
    }
}

function writeString(view, offset, string) {
    for (let i = 0; i < string.length; i++) {
        view.setUint8(offset + i, string.charCodeAt(i));
    }
}

function encodeWav(samples, sampleRate) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);

    writeString(view, 0, 'RIFF');
    view.setUint32(4, 36 + samples.length * 2, true);
    writeString(view, 8, 'WAVE');
    writeString(view, 12, 'fmt ');
    view.setUint32(16, 16, true); // PCM
    view.setUint16(20, 1, true);  // format
    view.setUint16(22, 1, true);  // mono
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeString(view, 36, 'data');
    view.setUint32(40, samples.length * 2, true);

    floatTo16BitPCM(view, 44, samples);
    return new Blob([view], { type: 'audio/wav' });
}

async function startMicRecording() {
    try {
        decodedMessage.textContent = '';
        decodeStatus.className = 'decode-status processing';
        decodeStatus.textContent = '🎤 Starting microphone...';

        micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        micAudioContext = new (window.AudioContext || window.webkitAudioContext)();
        micSampleRate = micAudioContext.sampleRate;

        micSource = micAudioContext.createMediaStreamSource(micStream);
        micProcessor = micAudioContext.createScriptProcessor(4096, 1, 1);
        micBuffers = [];

        micProcessor.onaudioprocess = (e) => {
            const input = e.inputBuffer.getChannelData(0);
            micBuffers.push(new Float32Array(input));
        };

        micSource.connect(micProcessor);
        micProcessor.connect(micAudioContext.destination);

        micStartBtn.disabled = true;
        micStopBtn.disabled = false;
        decodeStatus.className = 'decode-status processing';
        decodeStatus.textContent = '🎙️ Recording... click Stop & Decode when done.';
    } catch (err) {
        console.error('Mic start error:', err);
        decodeStatus.className = 'decode-status error';
        decodeStatus.textContent = `❌ Microphone error: ${err.message}`;
    }
}

async function stopMicRecordingAndDecode() {
    try {
        micStopBtn.disabled = true;
        decodeStatus.className = 'decode-status processing';
        decodeStatus.textContent = '⏳ Uploading and decoding...';

        if (micProcessor) micProcessor.disconnect();
        if (micSource) micSource.disconnect();
        if (micAudioContext) await micAudioContext.close();
        if (micStream) micStream.getTracks().forEach(t => t.stop());

        const length = micBuffers.reduce((acc, b) => acc + b.length, 0);
        const samples = new Float32Array(length);
        let offset = 0;
        for (const b of micBuffers) {
            samples.set(b, offset);
            offset += b.length;
        }

        const wavBlob = encodeWav(samples, micSampleRate);
        const form = new FormData();
        form.append('audio', wavBlob, 'mic_recording.wav');

        // Use the same bit duration the sender used in the UI (ms -> seconds)
        const bitDuration = parseFloat(bitDurationInput.value) / 1000;
        form.append('bit_duration', String(bitDuration));
        form.append('f0', '1200');
        form.append('f1', '2200');

        const resp = await fetch('/api/receive-upload', { method: 'POST', body: form });
        const data = await resp.json();

        if (data.success) {
            decodeStatus.className = 'decode-status success';
            decodeStatus.textContent = '✅ Message decoded successfully!';
            decodedMessage.textContent = data.message;
        } else {
            decodeStatus.className = 'decode-status error';
            decodeStatus.textContent = `❌ Decoding failed: ${data.error}`;
            decodedMessage.textContent = '';
        }
    } catch (err) {
        console.error('Mic stop/decode error:', err);
        decodeStatus.className = 'decode-status error';
        decodeStatus.textContent = `❌ Error: ${err.message}`;
        decodedMessage.textContent = '';
    } finally {
        micStartBtn.disabled = false;
        micStopBtn.disabled = true;
        micStream = null;
        micAudioContext = null;
        micSource = null;
        micProcessor = null;
        micBuffers = [];
    }
}

async function decodeMessage(filename) {
    decodeStatus.className = 'decode-status processing';
    decodeStatus.innerHTML = '<div class="spinner"></div> Decoding audio message...';
    decodedMessage.textContent = '';
    
    try {
        const response = await fetch(`/api/receive-message/${filename}`, {
            method: 'POST'
        });
        
        const data = await response.json();
        
        if (data.success) {
            decodeStatus.className = 'decode-status success';
            decodeStatus.textContent = '✅ Message decoded successfully!';
            decodedMessage.textContent = data.message;
            
            // Show statistics if available
            if (data.statistics) {
                const stats = data.statistics;
                decodeStatus.innerHTML += `
                    <div class="decode-stats">
                        <div class="stat-item">Preambles: ${stats.preambles || 0}</div>
                        <div class="stat-item">Frames: ${stats.frames_parsed || 0}</div>
                        <div class="stat-item">Errors corrected: ${stats.fec?.total_errors_corrected || 0}</div>
                        <div class="stat-item">Chunks: ${stats.chunks?.chunks_verified || 0}</div>
                    </div>
                `;
            }
        } else {
            decodeStatus.className = 'decode-status error';
            decodeStatus.textContent = `❌ Decoding failed: ${data.error}`;
            decodedMessage.textContent = '';
        }
    } catch (error) {
        console.error('Error decoding message:', error);
        decodeStatus.className = 'decode-status error';
        decodeStatus.textContent = `❌ Error: ${error.message}`;
        decodedMessage.textContent = '';
    }
}

function playMessage(filename) {
    audioElement.src = `/api/audio/${filename}`;
    audioPlayer.classList.add('active');
    audioElement.play();
    
    // Scroll to audio player
    audioPlayer.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

// Keyboard shortcuts
document.addEventListener('keydown', (e) => {
    // Escape to close modals
    if (e.key === 'Escape') {
        if (sendModal.classList.contains('active')) {
            closeSendModal();
        }
        if (receiveModal.classList.contains('active')) {
            closeReceiveModal();
        }
    }
    
    // Ctrl/Cmd + Enter to process message
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        if (sendModal.classList.contains('active')) {
            processMesage();
        }
    }
});

console.log('CommConnect frontend loaded successfully! 🎵');
