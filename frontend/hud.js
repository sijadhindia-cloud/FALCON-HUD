/* ==========================================================================
   FALCON-HUD MASTER FRONTEND INTERFACE (CORE PROCESSOR)
   ========================================================================== */

// --- GLOBAL STATE ---
let socket = null;
let currentTheme = 'cyan';
let weaponsLockActive = false;
let audioEngineEnabled = true;
let systemConnected = false;
let slzScanActive = false; // Off by default (ordinary times: visual AI deactivated)
let lastSonarPingPlay = 0;
let failureActive = false; // Emergency failure state tracker
let failedSystem = "";


// UI Elements Cached
const canvas = document.getElementById('camera-canvas');
const ctx = canvas.getContext('2d');
const svg = document.getElementById('hud-svg');
const pitchLadder = document.getElementById('pitch-ladder');
const pitchGimbal = document.getElementById('pitch-gimbal');
const compassScale = document.getElementById('compass-scale');
const speedTape = document.getElementById('speed-tape');
const altitudeTape = document.getElementById('altitude-tape');
const targetsGroup = document.getElementById('hud-targets-group');
const radarTargets = document.getElementById('radar-targets');
const logConsole = document.getElementById('log-console');
const alertBanner = document.getElementById('alert-banner');
const alertMessage = document.getElementById('alert-message');

// Sound synthesis frequencies and configurations
class AudioEngine {
    constructor() {
        this.ctx = null;
        this.volumeNode = null;
        this.ambientOsc = null;
    }

    init() {
        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            this.ctx = new AudioContext();
            
            // Master volume control
            this.volumeNode = this.ctx.createGain();
            this.volumeNode.gain.setValueAtTime(0.08, this.ctx.currentTime); // keep volume low
            this.volumeNode.connect(this.ctx.destination);
            
            // Start subtle high-tech ambient hum
            this.ambientOsc = this.ctx.createOscillator();
            this.ambientOsc.type = 'sawtooth';
            this.ambientOsc.frequency.setValueAtTime(55, this.ctx.currentTime); // low drone hum
            
            // Low-pass filter for ambient hum to make it smooth
            const filter = this.ctx.createBiquadFilter();
            filter.type = 'lowpass';
            filter.frequency.setValueAtTime(120, this.ctx.currentTime);
            
            const humGain = this.ctx.createGain();
            humGain.gain.setValueAtTime(0.15, this.ctx.currentTime);
            
            this.ambientOsc.connect(filter);
            filter.connect(humGain);
            humGain.connect(this.volumeNode);
            this.ambientOsc.start();
        } catch(e) {
            console.warn("Web Audio API not supported on this browser:", e);
        }
    }

    playClick() {
        if (!audioEngineEnabled || !this.ctx) return;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        
        osc.type = 'sine';
        osc.frequency.setValueAtTime(1500, this.ctx.currentTime);
        gain.gain.setValueAtTime(0.2, this.ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.05);
        
        osc.connect(gain);
        gain.connect(this.volumeNode);
        osc.start();
        osc.stop(this.ctx.currentTime + 0.06);
    }

    playBoot() {
        if (!audioEngineEnabled || !this.ctx) return;
        const now = this.ctx.currentTime;
        
        // Fast sweep up synthesizer tone
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(180, now);
        osc.frequency.exponentialRampToValueAtTime(1200, now + 0.8);
        
        gain.gain.setValueAtTime(0.3, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.9);
        
        osc.connect(gain);
        gain.connect(this.volumeNode);
        osc.start();
        osc.stop(now + 1.0);
        
        // Secondary confirmation ping
        setTimeout(() => {
            const osc2 = this.ctx.createOscillator();
            const gain2 = this.ctx.createGain();
            osc2.type = 'sine';
            osc2.frequency.setValueAtTime(880, this.ctx.currentTime);
            gain2.gain.setValueAtTime(0.4, this.ctx.currentTime);
            gain2.gain.exponentialRampToValueAtTime(0.001, this.ctx.currentTime + 0.5);
            osc2.connect(gain2);
            gain2.connect(this.volumeNode);
            osc2.start();
            osc2.stop(this.ctx.currentTime + 0.6);
        }, 800);
    }

    playLock() {
        if (!audioEngineEnabled || !this.ctx) return;
        const now = this.ctx.currentTime;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        
        osc.type = 'square';
        osc.frequency.setValueAtTime(980, now);
        osc.frequency.setValueAtTime(1280, now + 0.08);
        
        gain.gain.setValueAtTime(0.25, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
        
        osc.connect(gain);
        gain.connect(this.volumeNode);
        osc.start();
        osc.stop(now + 0.2);
    }

    playAlert() {
        if (!audioEngineEnabled || !this.ctx) return;
        const now = this.ctx.currentTime;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        
        osc.type = 'sine';
        osc.frequency.setValueAtTime(440, now);
        osc.frequency.linearRampToValueAtTime(320, now + 0.3);
        osc.frequency.linearRampToValueAtTime(440, now + 0.6);
        
        gain.gain.setValueAtTime(0.3, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.65);
        
        osc.connect(gain);
        gain.connect(this.volumeNode);
        osc.start();
        osc.stop(now + 0.7);
    }

    playSonarPing(frequency = 1200) {
        if (!audioEngineEnabled || !this.ctx) return;
        const now = this.ctx.currentTime;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        
        osc.type = 'sine';
        osc.frequency.setValueAtTime(frequency, now);
        osc.frequency.exponentialRampToValueAtTime(frequency * 0.5, now + 0.15);
        
        gain.gain.setValueAtTime(0.15, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
        
        osc.connect(gain);
        gain.connect(this.volumeNode);
        osc.start();
        osc.stop(now + 0.2);
    }
}

const audio = new AudioEngine();

// --- VISOR INTERACTIVE INITIALIZATION BOOTLOADER ---
window.addEventListener('DOMContentLoaded', () => {
    const bootBtn = document.getElementById('boot-btn');
    const bootOverlay = document.getElementById('boot-overlay');
    const lines = [
        "SYSTEM_LINK: CONNECTED TO CONTROLLER GATEWAY.",
        "LOAD_ASSETS: SYNTHESIZED SOUND MODULES STANDBY...",
        "CONNECTING TACTICAL FOV DISPLAY CAMERA LINK...",
        "COMPILING INSTRUMENT DATA (HORIZON/COMPASS/SCALES)...",
        "COGNITIVE DEPLOYMENT COMPLETE. VISOR INTERFACE ONLINE."
    ];
    
    let lineIdx = 0;
    const interval = setInterval(() => {
        if (lineIdx < lines.length) {
            writeLogLine(lines[lineIdx], "boot-log-container");
            lineIdx++;
        } else {
            clearInterval(interval);
            bootBtn.innerText = "INITIALIZE VISOR LINK";
            bootBtn.removeAttribute('disabled');
            bootBtn.classList.add('ready');
        }
    }, 600);

    bootBtn.addEventListener('click', () => {
        // Initialize Web Audio context (requires user gesture)
        audio.init();
        audio.playBoot();
        
        bootOverlay.style.opacity = 0;
        setTimeout(() => {
            bootOverlay.style.display = 'none';
            // Start server communications
            initWebSocket();
        }, 1000);
    });

    // Populate instrument scales static structures
    setupStaticHUDInstruments();
});

// --- HELPER LOG WRITER ---
function writeLogLine(msg, targetId = "log-console") {
    const consoleEl = document.getElementById(targetId);
    if (!consoleEl) return;
    
    const div = document.createElement('div');
    const timestamp = new Date().toLocaleTimeString();
    div.innerHTML = `<span style="opacity: 0.5;">[${timestamp}]</span> ${msg}`;
    consoleEl.appendChild(div);
    consoleEl.scrollTop = consoleEl.scrollHeight;
}

// --- STATIC INSTRUMENT SCALE BUILDERS ---
function setupStaticHUDInstruments() {
    // 1. Build Speed Scale Tapes (0 to 100 meters per second)
    let speedHTML = '';
    // Draw markers from 0 up to 100
    for (let i = 100; i >= 0; i -= 5) {
        const isMajor = i % 10 === 0;
        const cls = isMajor ? 'scale-mark scale-mark-major' : 'scale-mark';
        speedHTML += `<div class="${cls}">${isMajor ? i : ''}</div>`;
    }
    speedTape.innerHTML = speedHTML;

    // 2. Build Altitude Scale Tapes (0 to 300 meters)
    let altHTML = '';
    // Draw markers from 0 up to 300
    for (let i = 300; i >= 0; i -= 10) {
        const isMajor = i % 50 === 0;
        const cls = isMajor ? 'scale-mark scale-mark-major' : 'scale-mark';
        altHTML += `<div class="${cls}">${isMajor ? i : ''}</div>`;
    }
    altitudeTape.innerHTML = altHTML;

    // 3. Build Compass Scale SVG
    // Compass spans from 0 to 360, wrapping around. We repeat labels to allow smooth infinite slide.
    let compassSVG = '';
    const headingLabels = {
        0: 'N', 45: 'NE', 90: 'E', 135: 'SE', 180: 'S', 225: 'SW', 270: 'W', 315: 'NW'
    };

    // Render scale ticks from -180 to 540 degrees to allow smooth scrolling wrapping around
    for (let deg = -180; deg <= 540; deg += 5) {
        const xPos = deg * 3.5; // Scale: 3.5 pixels per degree
        const normDeg = (deg + 360) % 360;
        const isMajor = deg % 15 === 0;
        const label = headingLabels[normDeg];
        
        if (label) {
            // Label N, E, S, W
            compassSVG += `<line x1="${xPos}" y1="0" x2="${xPos}" y2="20" class="compass-line-major" />`;
            compassSVG += `<text x="${xPos}" y="35" class="compass-text">${label}</text>`;
        } else if (isMajor) {
            // Draw numeric headings (e.g. 30, 60...)
            compassSVG += `<line x1="${xPos}" y1="0" x2="${xPos}" y2="15" class="compass-line-major" />`;
            compassSVG += `<text x="${xPos}" y="32" class="compass-text" style="font-size: 11px;">${normDeg}</text>`;
        } else {
            // Minor tick marks
            compassSVG += `<line x1="${xPos}" y1="0" x2="${xPos}" y2="8" class="compass-line" />`;
        }
    }
    compassScale.innerHTML = compassSVG;

    // 4. Build Central Pitch Ladder lines
    let pitchLines = '';
    // Pitch angles from -90 to +90 degrees, steps of 10
    for (let p = -80; p <= 80; p += 10) {
        if (p === 0) continue; // Skip zero since horizon handles it
        const yPos = p * -6; // Scale: -6 pixels per degree
        const text = Math.abs(p);
        
        // Draw left and right brackets for flight director ladder
        pitchLines += `
            <g opacity="0.6">
                <!-- Left tick -->
                <line x1="-50" y1="${yPos}" x2="-15" y2="${yPos}" stroke="currentColor" stroke-width="1.5" />
                <line x1="-50" y1="${yPos}" x2="-50" y2="${yPos + (p > 0 ? 8 : -8)}" stroke="currentColor" stroke-width="1.5" />
                <text x="-65" y="${yPos + 4}" fill="currentColor" font-size="11" text-anchor="end">${text}</text>
                
                <!-- Right tick -->
                <line x1="15" y1="${yPos}" x2="50" y2="${yPos}" stroke="currentColor" stroke-width="1.5" />
                <line x1="50" y1="${yPos}" x2="50" y2="${yPos + (p > 0 ? 8 : -8)}" stroke="currentColor" stroke-width="1.5" />
                <text x="65" y="${yPos + 4}" fill="currentColor" font-size="11" text-anchor="start">${text}</text>
            </g>
        `;
    }
    pitchLadder.innerHTML = pitchLines;
}

// --- WEBSOCKET SYNC LINK ---
function initWebSocket() {
    writeLogLine("ESTABLISHING SYSTEM WEBSOCKET CONNECTION...");
    
    // Automatically connect to backend running locally
    const wsUrl = `ws://${window.location.host}/ws`;
    socket = new WebSocket(wsUrl);
    
    socket.onopen = () => {
        systemConnected = true;
        writeLogLine("WEBSOCKET CONNECTED. TELEMETRY STREAM ACTIVE.");
        document.getElementById('system-link-text').innerText = "ONLINE";
        document.getElementById('system-link-text').className = "text-success";
        audio.playClick();
    };
    
    socket.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            processHUDFrame(data);
        } catch (e) {
            console.error("Frame compilation logic exception:", e);
        }
    };
    
    socket.onerror = (err) => {
        console.error("Socket communications telemetry error:", err);
    };
    
    socket.onclose = () => {
        systemConnected = false;
        writeLogLine("SYSTEM CONNECTION INTERRUPTED. LINK CRITICAL.", "log-console");
        document.getElementById('system-link-text').innerText = "LINK LOST";
        document.getElementById('system-link-text').className = "text-danger";
        audio.playAlert();
        
        // Retry connection in 3 seconds
        setTimeout(initWebSocket, 3000);
    };
}

// --- TELEMETRY & IMAGE RENDER PIPELINE ---
let lastFrameTime = Date.now();
let lastLockPlay = 0;

function processHUDFrame(data) {
    // 1. Calculate and display FPS metrics
    const now = Date.now();
    const fps = Math.round(1000 / (now - lastFrameTime));
    lastFrameTime = now;

    // 2. Decode base64 frame stream and render to screen
    const base64Image = data.image;
    const img = new Image();
    img.onload = () => {
        // Set canvas dims dynamically matching viewport
        canvas.width = canvas.clientWidth;
        canvas.height = canvas.clientHeight;
        
        // Draw frame centered keeping cinematic aspect ratio
        const cw = canvas.width;
        const ch = canvas.height;
        const iw = img.width;
        const ih = img.height;
        
        const hRatio = cw / iw;
        const vRatio = ch / ih;
        const ratio = Math.max(hRatio, vRatio); // center crop / cover
        
        const shiftX = (cw - iw * ratio) / 2;
        const shiftY = (ch - ih * ratio) / 2;
        
        ctx.clearRect(0, 0, cw, ch);
        ctx.drawImage(img, 0, 0, iw, ih, shiftX, shiftY, iw * ratio, ih * ratio);
        
        // Store scaling parameters globally for vector projections
        window.hudProjection = {
            scale: ratio,
            offsetX: shiftX,
            offsetY: shiftY,
            originalWidth: iw,
            originalHeight: ih
        };
        
        // Render Bounding vector locks onto SVG layer
        renderTargetLocks(data.detections);
        
        // Render Safe Landing Zone overlays
        renderLandingZone(data.landing_zone);
    };
    img.src = "data:image/jpeg;base64," + base64Image;

    // 3. Render telemetry overlays
    const telemetry = data.telemetry;
    const mode = data.mode;
    
    // Update Mode Badge
    document.getElementById('detector-mode-badge').innerText = mode.replace('_', ' ');
    if (mode === 'AIRSIM') {
        document.getElementById('detector-mode-badge').className = "mode-badge text-success";
    } else {
        document.getElementById('detector-mode-badge').className = "mode-badge text-warning";
    }

    // Telemetry cards update
    const speed = telemetry.velocity ? telemetry.velocity.speed : 0;
    const alt = telemetry.altitude || 0;
    const pitch = telemetry.orientation ? telemetry.orientation.pitch : 0;
    const roll = telemetry.orientation ? telemetry.orientation.roll : 0;
    const heading = telemetry.orientation ? telemetry.orientation.yaw : 0;
    
    document.getElementById('tel-speed').innerText = speed.toFixed(1);
    document.getElementById('tel-alt').innerText = alt.toFixed(1);
    document.getElementById('tel-pitch').innerText = `${pitch.toFixed(1)}°`;
    document.getElementById('tel-roll').innerText = `${roll.toFixed(1)}°`;
    
    document.getElementById('speed-value').innerText = Math.round(speed);
    document.getElementById('alt-value').innerText = Math.round(alt);

    // Update Telemetry Progress Bar speed
    const maxSpeedCap = 30.0; // scale speeds to 30 m/s
    const speedPercentage = Math.min(100, (speed / maxSpeedCap) * 100);
    document.getElementById('speed-indicator-bar').style.width = `${speedPercentage}%`;

    // 4. Move Primary Instrument scales (CSS translations)
    // Speed Tape: 10 units = 20px (2px per unit), center is at 0 (top offset starts from grid height)
    // As speed goes up, tape moves down. Speed tape starts with 100 at top, 0 at bottom.
    // Length is 100 units * 4px = 400px.
    // 20px per 5 units = 4px per unit.
    const speedOffsetY = -(100 - speed) * 4 + 190; // offset centering calculation
    speedTape.style.transform = `translateY(${speedOffsetY}px)`;

    // Altitude Tape: 10 units = 20px (2px per unit)
    // Tape has 300 at top, 0 at bottom. Ticks steps of 10.
    // Length is 30 ticks * 20px = 600px.
    // 2px per unit.
    const altOffsetY = -(300 - alt) * 2 + 190;
    altitudeTape.style.transform = `translateY(${altOffsetY}px)`;

    // 5. Update Center Horizon Pitch & Roll Gimbal
    // Move pitch ladder: Z-rotation for roll, Y-translation for pitch
    // Scale: 6px per degree pitch
    const pitchOffsetTranslate = pitch * 6;
    pitchLadder.style.transform = `translateY(${pitchOffsetTranslate}px)`;
    
    // Rotate gimbal based on roll (inverted coordinate matching visor pitch axes)
    pitchGimbal.style.transform = `translate(960px, 540px) rotate(${-roll}deg)`;

    // 6. Sliding Compass tape heading
    // Compass Scale uses 3.5px per degree. Direction is inverted.
    const compassOffsetX = -heading * 3.5;
    compassScale.style.transform = `translateX(${compassOffsetX}px)`;

    // 7. Check critical flight parameters for warning triggers
    triggerWarningsCheck(alt, speed, pitch, roll);

    // 8. Process external failure triggers from Arjun's simulator Streamlit controller
    if (data.failure_state) {
        const failure = data.failure_state;
        
        if (failure.active) {
            // Trigger failure override state
            if (!failureActive) {
                failureActive = true;
                failedSystem = failure.system || "UNKNOWN SYSTEM";
                writeLogLine(`[EMERGENCY] HARDWARE FAILURE DETECTED: ${failedSystem.toUpperCase()} CRITICAL!`, "log-console");
                writeLogLine("TACTICAL: INITIATING AUTONOMOUS VISUAL AI SAFE LANDING SCAN...", "log-console");
                
                // Automatically activate SLZ scan visualizer
                slzScanActive = true;
                const btn = document.getElementById('btn-slz');
                if (btn) {
                    btn.innerText = "ACTIVE (EMERG)";
                    btn.className = "btn-toggle text-warning pulsing";
                }
                
                audio.playAlert();
            }
            
            // Override the standard alarm banner to show the critical failure message
            const banner = document.getElementById('alert-banner');
            const msgEl = document.getElementById('alert-message');
            if (banner && msgEl) {
                banner.className = "alert-banner-active";
                msgEl.innerText = `CRITICAL FAILURE: ${failedSystem.toUpperCase()} [${(failure.message || "EMERGENCY SAFE LANDING ACTIVE").toUpperCase()}]`;
            }
            
            // Speed up sound alert ping interval to mock emergency
            const nowTime = Date.now();
            if (nowTime - lastLockPlay > 600) { // faster beep rate under failure
                audio.playAlert();
                lastLockPlay = nowTime;
            }
            
        } else {
            // Restore from failure state if it was previously active
            if (failureActive) {
                failureActive = false;
                failedSystem = "";
                writeLogLine("TACTICAL: HARDWARE FAILURE RESOLVED. RETURNING SYSTEM CORES TO NOMINAL.", "log-console");
                
                // Restore SLZ scan visualizer to off (nominal ordinary state)
                slzScanActive = false;
                const btn = document.getElementById('btn-slz');
                if (btn) {
                    btn.innerText = "OFFLINE";
                    btn.className = "btn-toggle text-danger";
                    btn.classList.remove('pulsing');
                }
                
                const banner = document.getElementById('alert-banner');
                if (banner) {
                    banner.className = "alert-banner-hidden";
                }
            }
        }
    }
}


// --- TACTICAL COLLISION & BATTERY WARNING SYSTEM ---
function triggerWarningsCheck(alt, speed, pitch, roll) {
    let hasAlert = false;
    let msg = "";

    if (alt < 10.0 && speed > 5.0) {
        hasAlert = true;
        msg = "ALTITUDE CRITICAL - GROUND CLOSE";
    } else if (Math.abs(roll) > 45.0 || Math.abs(pitch) > 30.0) {
        hasAlert = true;
        msg = "ATTITUDE ANGLE EXCEEDS SAFE LEVEL";
    }

    if (hasAlert) {
        alertBanner.className = "alert-banner-active";
        alertMessage.innerText = msg;
        
        // Slow pulse beep on system alerts
        const now = Date.now();
        if (now - lastLockPlay > 1200) {
            audio.playAlert();
            lastLockPlay = now;
            writeLogLine(`[WARNING] SYSTEM EXCURSION DETECTED: ${msg}`, "log-console");
        }
    } else {
        alertBanner.className = "alert-banner-hidden";
    }
}

// --- RENDER DYNAMIC VECTOR HUD RETICLES ---
function renderTargetLocks(detections) {
    targetsGroup.innerHTML = '';
    radarTargets.innerHTML = '';
    
    if (!detections || detections.length === 0 || !window.hudProjection) return;
    
    const proj = window.hudProjection;
    
    // Target audio trigger flag
    let playLockSound = false;

    detections.forEach((det, idx) => {
        // Box coordinates on source image
        const bx1 = det.box[0];
        const by1 = det.box[1];
        const bx2 = det.box[2];
        const by2 = det.box[3];
        
        // Map source dimensions to dynamic viewport dimensions
        const x1 = bx1 * proj.scale + proj.offsetX;
        const y1 = by1 * proj.scale + proj.offsetY;
        const x2 = bx2 * proj.scale + proj.offsetX;
        const y2 = by2 * proj.scale + proj.offsetY;
        
        const w = x2 - x1;
        const h = y2 - y1;
        const cx = x1 + w/2;
        const cy = y1 + h/2;

        // Skip bounding drawings if they are fully out of browser bounds
        if (cx < 0 || cx > window.innerWidth || cy < 0 || cy > window.innerHeight) return;

        // Generate target locking bracket (Iron Man HUD targeting elements)
        const targetColor = det.class.includes("HOSTILE") ? "#ff3b30" : (weaponsLockActive ? "#ffaa00" : "var(--hud-primary)");
        const idTag = `TGT_${String(idx+1).padStart(2, '0')}`;
        
        // Create rotating bracket corners
        const cornerSize = Math.max(8, Math.min(20, w * 0.15));
        const lockOffset = weaponsLockActive ? 2 : 6;
        
        // Vector paths representing L-shape corners
        const cornersPath = `
            M ${x1 - lockOffset} ${y1 - lockOffset + cornerSize} L ${x1 - lockOffset} ${y1 - lockOffset} L ${x1 - lockOffset + cornerSize} ${y1 - lockOffset}
            M ${x2 + lockOffset - cornerSize} ${y1 - lockOffset} L ${x2 + lockOffset} ${y1 - lockOffset} L ${x2 + lockOffset} ${y1 - lockOffset + cornerSize}
            M ${x2 + lockOffset} ${y2 + lockOffset - cornerSize} L ${x2 + lockOffset} ${y2 + lockOffset} L ${x2 + lockOffset - cornerSize} ${y2 + lockOffset}
            M ${x1 - lockOffset + cornerSize} ${y2 + lockOffset} L ${x1 - lockOffset} ${y2 + lockOffset} L ${x1 - lockOffset} ${y2 + lockOffset - cornerSize}
        `;
        
        // Draw tracking locks SVG tags
        let lockingSpinner = '';
        if (weaponsLockActive) {
            lockingSpinner = `
                <circle cx="${cx}" cy="${cy}" r="${Math.max(w, h)/1.5}" stroke="#ffaa00" stroke-width="1" fill="none" stroke-dasharray="10 30" opacity="0.8">
                    <animateTransform attributeName="transform" type="rotate" from="0 ${cx} ${cy}" to="360 ${cx} ${cy}" dur="3s" repeatCount="indefinite" />
                </circle>
            `;
        }

        const distanceText = det.distance ? `${det.distance}M` : `${Math.round(200 / (w/proj.scale))}M`;
        const labelText = `${idTag} [${det.class.toUpperCase()}] // ${Math.round(det.confidence*100)}% // DST:${distanceText}`;

        // Create tracking SVG components
        const targetSVG = `
            <g class="hud-target-locked">
                <!-- Outer Corners -->
                <path d="${cornersPath}" stroke="${targetColor}" fill="none" stroke-width="2" opacity="0.95" />
                
                <!-- Bounding Box Wireframe -->
                <rect x="${x1}" y="${y1}" width="${w}" height="${h}" stroke="${targetColor}" fill="none" stroke-width="0.7" opacity="0.3" stroke-dasharray="4 4" />
                
                <!-- Center point -->
                <circle cx="${cx}" cy="${cy}" r="3" fill="${targetColor}" opacity="0.8" />
                
                <!-- Locking Spinners -->
                ${lockingSpinner}
                
                <!-- Indicator Labels Line Callouts -->
                <line x1="${x2 + lockOffset}" y1="${y1 - lockOffset}" x2="${x2 + lockOffset + 20}" y2="${y1 - lockOffset - 15}" stroke="${targetColor}" stroke-width="1.5" opacity="0.75" />
                <line x1="${x2 + lockOffset + 20}" y1="${y1 - lockOffset - 15}" x2="${x2 + lockOffset + 150}" y2="${y1 - lockOffset - 15}" stroke="${targetColor}" stroke-width="1.5" opacity="0.75" />
                
                <!-- Floating Info Panel Text -->
                <text x="${x2 + lockOffset + 25}" y="${y1 - lockOffset - 22}" fill="${targetColor}" class="hud-target-label">${labelText}</text>
            </g>
        `;
        targetsGroup.innerHTML += targetSVG;

        // --- MAP DETECTED OBJECTS TO TACTICAL SENSOR SWEEP RADAR ---
        // Find relative coordinates on canvas screen (cx, cy) mapped to a [-1, 1] relative grid
        const canvasCx = window.innerWidth / 2;
        const canvasCy = window.innerHeight / 2;
        
        // Relative horizontal offset translates to polar angles
        const relX = (cx - canvasCx) / canvasCx; // relative value from -1.0 to 1.0
        // Relative vertical offset translates to radial distance
        // Closer to bottom of screen = closer distance, closer to top = further
        const scaleDist = Math.max(0.1, Math.min(1.0, (1 - (cy / window.innerHeight))));
        
        // Map parameters to radar coordinate circles (radar radius 70px, centered at [70px, 70px])
        const radarRadius = 70;
        // Compute displacement angle
        const radarAngle = relX * (Math.PI / 4.5) - (Math.PI / 2); // +/- 20 degrees wedge
        const radarDist = scaleDist * radarRadius * 0.9;
        
        const rx = 70 + radarDist * Math.cos(radarAngle);
        const ry = 70 + radarDist * Math.sin(radarAngle);

        // Append radar pin
        const pinColor = det.class.includes("HOSTILE") ? "#ff3b30" : "var(--hud-primary)";
        const radarPinHTML = `<div class="radar-pin" style="left: ${rx}px; top: ${ry}px; background-color: ${pinColor}; color: ${pinColor}"></div>`;
        radarTargets.innerHTML += radarPinHTML;
        
        // Trigger alert locks on close range hostile targets
        if (det.class.includes("HOSTILE") || weaponsLockActive) {
            playLockSound = true;
        }
    });

    // Trigger lock alerts sound
    if (playLockSound) {
        const now = Date.now();
        if (now - lastLockPlay > 900) {
            audio.playLock();
            lastLockPlay = now;
            writeLogLine(`TACTICAL: TARGET FOCUS ACQUIRED [${detections.length} DETECTED]`, "log-console");
        }
    }
}

// --- INTERACTIVE VISOR LINK SETTINGS ---

// Preset Color Palettes Hot-Swap
function changeTheme(theme) {
    audio.playClick();
    document.body.className = `theme-${theme}`;
    currentTheme = theme;
    
    // Update theme preset button active states
    const btns = document.querySelectorAll('.btn-preset');
    btns.forEach(btn => {
        if (btn.innerText.toLowerCase() === theme.replace('cyan', 'cyber').replace('amber', 'stark').replace('green', 'stealth').replace('red', 'alarm')) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
    
    writeLogLine(`VISOR COGNITIVE CORES CONVERTED TO PRESET: ${theme.toUpperCase()}`);
}

// Enable/Disable Weapons targeting locks
function toggleWeaponsSys() {
    audio.playClick();
    weaponsLockActive = !weaponsLockActive;
    
    const btn = document.getElementById('btn-weapons');
    if (weaponsLockActive) {
        btn.innerText = "ACTIVE-LOCK";
        btn.className = "btn-toggle text-warning";
        writeLogLine("TACTICAL SYSTEMS INITIATED: AERIAL LOCK-ON ARMED.");
        audio.playLock();
    } else {
        btn.innerText = "OFFLINE";
        btn.className = "btn-toggle text-danger";
        writeLogLine("TACTICAL SYSTEMS SHUT DOWN: WEAPONS UNLOCKED.");
    }
}

// Toggle visor volume sounds
function toggleAudioEngine() {
    audioEngineEnabled = !audioEngineEnabled;
    const btn = document.getElementById('btn-audio');
    if (audioEngineEnabled) {
        btn.innerText = "ACTIVE";
        btn.className = "btn-toggle text-success";
        writeLogLine("VISOR AUDIO CORES ACTIVATED.");
        audio.playClick();
    } else {
        btn.innerText = "MUTED";
        btn.className = "btn-toggle text-danger";
        writeLogLine("VISOR AUDIO CORES SILENCED.");
    }
}

// Toggle safe landing zone scanning mesh
function toggleSLZScan() {
    audio.playClick();
    slzScanActive = !slzScanActive;
    const btn = document.getElementById('btn-slz');
    const landingGroup = document.getElementById('hud-landing-group');
    
    if (slzScanActive) {
        btn.innerText = "ACTIVE";
        btn.className = "btn-toggle text-success";
        writeLogLine("SLZ SENSOR SCANNING ENGAGED.");
    } else {
        btn.innerText = "OFFLINE";
        btn.className = "btn-toggle text-danger";
        if (landingGroup) landingGroup.innerHTML = '';
        writeLogLine("SLZ SENSOR STANDBY.");
    }
}

// --- RENDER SAFE LANDING ZONE OVERLAYS ---
function renderLandingZone(lz) {
    const landingGroup = document.getElementById('hud-landing-group');
    if (!landingGroup) return;
    
    // Clear previous drawing
    landingGroup.innerHTML = '';
    
    if (!slzScanActive || !lz || !window.hudProjection) return;
    
    const proj = window.hudProjection;
    
    // 1. Draw Grid Cells Mesh
    if (lz.cells && lz.cells.length > 0) {
        let gridHTML = '';
        lz.cells.forEach(cell => {
            const bx1 = cell.box[0];
            const by1 = cell.box[1];
            const bx2 = cell.box[2];
            const by2 = cell.box[3];
            
            // Map coordinates using current projections
            const x1 = bx1 * proj.scale + proj.offsetX;
            const y1 = by1 * proj.scale + proj.offsetY;
            const x2 = bx2 * proj.scale + proj.offsetX;
            const y2 = by2 * proj.scale + proj.offsetY;
            
            const w = x2 - x1;
            const h = y2 - y1;
            
            // Check if cell is within screen limits
            if (x1 < 0 || x2 > window.innerWidth || y1 < 0 || y2 > window.innerHeight) return;
            
            let strokeColor = "rgba(0, 243, 255, 0.2)"; // faint cyan/blue default
            let fillStyle = "none";
            
            if (cell.obstacle) {
                strokeColor = "rgba(255, 59, 48, 0.4)"; // red for obstacle
                fillStyle = "rgba(255, 59, 48, 0.05)";
            } else if (cell.score > 80) {
                strokeColor = "rgba(0, 255, 102, 0.4)"; // green for highly suitable
                fillStyle = "rgba(0, 255, 102, 0.03)";
            } else if (cell.score < 50) {
                strokeColor = "rgba(255, 170, 0, 0.3)"; // amber for low suitability
                fillStyle = "rgba(255, 170, 0, 0.02)";
            }
            
            // Draw grid cell wireframe block
            gridHTML += `
                <rect x="${x1}" y="${y1}" width="${w}" height="${h}" 
                      stroke="${strokeColor}" stroke-width="0.8" fill="${fillStyle}" 
                      stroke-dasharray="2 3" />
                <circle cx="${x1 + w/2}" cy="${y1 + h/2}" r="1.5" fill="${strokeColor}" opacity="0.4" />
            `;
        });
        landingGroup.innerHTML += gridHTML;
    }
    
    // 2. Draw Holographic Best Landing Pad Lock-On
    if (lz.best_zone && lz.best_zone.box) {
        const bbox = lz.best_zone.box;
        const score = lz.best_zone.score;
        
        const bx1 = bbox[0];
        const by1 = bbox[1];
        const bx2 = bbox[2];
        const by2 = bbox[3];
        
        const x1 = bx1 * proj.scale + proj.offsetX;
        const y1 = by1 * proj.scale + proj.offsetY;
        const x2 = bx2 * proj.scale + proj.offsetX;
        const y2 = by2 * proj.scale + proj.offsetY;
        
        const w = x2 - x1;
        const h = y2 - y1;
        const cx = x1 + w/2;
        const cy = y1 + h/2;
        
        if (cx >= 0 && cx <= window.innerWidth && cy >= 0 && cy <= window.innerHeight) {
            // Colors: Cyan default, amber if borderline, red if unsafe
            let padColor = "var(--hud-primary)";
            let statusText = "CONFIRMED";
            
            if (score > 85) {
                padColor = "#00ff66"; // glowing bright green
                statusText = "OPTIMAL";
            } else if (score > 70) {
                padColor = "#ffaa00"; // amber
                statusText = "CAUTION";
            } else {
                padColor = "#ff3b30"; // red (should not happen as best_zone score > 70 is required)
                statusText = "UNSAFE";
            }
            
            const radius = Math.max(w, h) / 1.4;
            const dashArray = "6 8";
            
            // Drawing the beautiful multi-layer holographic landing pad
            const holographicPadHTML = `
                <g class="hud-target-locked">
                    <!-- Outer Halo -->
                    <circle cx="${cx}" cy="${cy}" r="${radius}" stroke="${padColor}" stroke-width="1.5" fill="none" opacity="0.8" />
                    
                    <!-- Inner Rotating Ring -->
                    <circle cx="${cx}" cy="${cy}" r="${radius - 8}" stroke="${padColor}" stroke-width="1.2" fill="none" stroke-dasharray="${dashArray}" opacity="0.9">
                        <animateTransform attributeName="transform" type="rotate" from="0 ${cx} ${cy}" to="360 ${cx} ${cy}" dur="4s" repeatCount="indefinite" />
                    </circle>
                    
                    <!-- Centering ticks -->
                    <line x1="${cx - radius - 5}" y1="${cy}" x2="${cx - radius + 5}" y2="${cy}" stroke="${padColor}" stroke-width="2" />
                    <line x1="${cx + radius - 5}" y1="${cy}" x2="${cx + radius + 5}" y2="${cy}" stroke="${padColor}" stroke-width="2" />
                    <line x1="${cx}" y1="${cy - radius - 5}" x2="${cx}" y2="${cy - radius + 5}" stroke="${padColor}" stroke-width="2" />
                    <line x1="${cx}" y1="${cy + radius - 5}" x2="${cx}" y2="${cy + radius + 5}" stroke="${padColor}" stroke-width="2" />
                    
                    <!-- Central Holographic "H" Symbol -->
                    <text x="${cx}" y="${cy + 10}" fill="${padColor}" font-family="'Orbitron', sans-serif" font-weight="900" font-size="28px" text-anchor="middle" style="letter-spacing: 0; text-shadow: 0 0 10px ${padColor};">H</text>
                    
                    <!-- Bracket bounds -->
                    <path d="M ${x1} ${y1 + 15} L ${x1} ${y1} L ${x1 + 15} ${y1}" stroke="${padColor}" stroke-width="2" fill="none" />
                    <path d="M ${x2 - 15} ${y1} L ${x2} ${y1} L ${x2} ${y1 + 15}" stroke="${padColor}" stroke-width="2" fill="none" />
                    <path d="M ${x2} ${y2 - 15} L ${x2} ${y2} L ${x2 - 15} ${y2}" stroke="${padColor}" stroke-width="2" fill="none" />
                    <path d="M ${x1 + 15} ${y2} L ${x1} ${y2} L ${x1} ${y2 - 15}" stroke="${padColor}" stroke-width="2" fill="none" />
                    
                    <!-- Callout line -->
                    <line x1="${x1}" y1="${y1}" x2="${x1 - 25}" y2="${y1 - 20}" stroke="${padColor}" stroke-width="1.5" opacity="0.8" />
                    <line x1="${x1 - 25}" y1="${y1 - 20}" x2="${x1 - 150}" y2="${y1 - 20}" stroke="${padColor}" stroke-width="1.5" opacity="0.8" />
                    
                    <!-- Callout label text -->
                    <text x="${x1 - 145}" y="${y1 - 26}" fill="${padColor}" font-family="'Share Tech Mono', monospace" font-size="11px" font-weight="bold">
                        SLZ STATUS: ${statusText}
                    </text>
                    <text x="${x1 - 145}" y="${y1 - 8}" fill="${padColor}" font-family="'Share Tech Mono', monospace" font-size="10px" opacity="0.8">
                        LSI INDEX: ${score}% // SAFE APCH
                    </text>
                </g>
            `;
            landingGroup.innerHTML += holographicPadHTML;
            
            // 3. Audio Sonar Ping warning synthesizer
            const screenCx = window.innerWidth / 2;
            const screenCy = window.innerHeight / 2;
            const dx = cx - screenCx;
            const dy = cy - screenCy;
            const dist = Math.sqrt(dx*dx + dy*dy);
            
            const intervalMs = Math.max(250, Math.min(1500, dist * 1.5));
            const now = Date.now();
            if (now - lastSonarPingPlay > intervalMs) {
                const pitchFreq = Math.max(800, 1600 - dist * 1.2);
                audio.playSonarPing(pitchFreq);
                lastSonarPingPlay = now;
                
                if (Math.random() < 0.15) {
                    writeLogLine(`SLZ RADAR: SCANNER LOCKED. TARGET CENTERING OFFSET: ${Math.round(dist)}px`);
                }
            }
        }
    } else {
        // No best zone found, draw flashing warning indicator
        const screenCx = window.innerWidth / 2;
        const screenCy = window.innerHeight / 2;
        
        const searchHTML = `
            <g opacity="0.5">
                <circle cx="${screenCx}" cy="${screenCy + 100}" r="40" stroke="var(--hud-primary)" stroke-width="1.2" fill="none" stroke-dasharray="4 6">
                    <animateTransform attributeName="transform" type="rotate" from="0 ${screenCx} ${screenCy + 100}" to="-360 ${screenCx} ${screenCy + 100}" dur="6s" repeatCount="indefinite" />
                </circle>
                <text x="${screenCx}" y="${screenCy + 155}" fill="var(--hud-primary)" font-family="'Share Tech Mono', monospace" font-size="12px" font-weight="bold" text-anchor="middle" opacity="0.8">
                    <animate attributeName="opacity" values="0.4;1.0;0.4" dur="2s" repeatCount="indefinite" />
                    SEARCHING FOR VALID SLZ...
                </text>
            </g>
        `;
        landingGroup.innerHTML += searchHTML;
    }
}
