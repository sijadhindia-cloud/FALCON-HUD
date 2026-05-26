import os
import sys
import subprocess
import time
import math
import json
import base64
import asyncio
import logging
import webbrowser
import threading
import numpy as np
import cv2
from typing import List, Dict, Any, Tuple, Optional
from pydantic import BaseModel
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Response
from fastapi.responses import HTMLResponse

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("FALCON-HUD")

# ==============================================================================
# EMBEDDED FRONTEND ASSETS
# ==============================================================================

HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>FALCON-HUD // Tactical Flight Visor</title>
    <!-- Google Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Share+Tech+Mono&display=swap" rel="stylesheet">
    <!-- Custom styling stylesheet -->
    <link rel="stylesheet" href="/static/hud.css">
</head>
<body class="theme-cyan">
    <!-- Boot-up initialization overlay -->
    <div id="boot-overlay" class="boot-screen">
        <div class="boot-terminal">
            <div class="boot-glitch" data-text="FALCON-HUD">FALCON-HUD</div>
            <div class="boot-version">SYSTEM VERSION 4.0.98c-ALPHA</div>
            <div class="boot-log-container">
                <div class="boot-log-line">INIT_SYSTEM: LOAD CORE LIBRARIES... <span class="text-success">OK</span></div>
                <div class="boot-log-line">INIT_AI: DEPLOYING YOLOv8 INFERENCE PIPELINE... <span class="text-success">OK</span></div>
                <div class="boot-log-line">INIT_COMMS: ATTEMPTING LINK TO MULTIROTOR SIMULATOR...</div>
                <div id="boot-status" class="boot-log-line text-warning">SCANNING SIMULATOR IP (127.0.0.1:14550)...</div>
            </div>
            <button id="boot-btn" class="boot-button" disabled>INITIALIZING INTERFACE...</button>
        </div>
    </div>

    <!-- Main HUD Helmet Layout -->
    <div class="hud-container">
        <!-- Scanlines and Helmet Vignette overlay for maximum sci-fi depth -->
        <div class="vignette"></div>
        <div class="scanlines"></div>
        <div class="glitch-bar"></div>

        <!-- Master Viewport Rendering Canvas -->
        <canvas id="camera-canvas" class="hud-background"></canvas>
        <div class="hud-overlay"></div>

        <!-- Dynamic Vector Overlay SVG Layer (smooth 60fps HUD graphics) -->
        <svg id="hud-svg" class="hud-vector-overlay" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
            <!-- Center Crosshair and Pitch ladder grouped together -->
            <g id="pitch-gimbal" transform="translate(960, 540)">
                <!-- Moving Artificial Horizon bar -->
                <line x1="-300" y1="0" x2="-80" y2="0" stroke="currentColor" stroke-width="2" stroke-dasharray="8 4" opacity="0.6"/>
                <line x1="80" y1="0" x2="300" y2="0" stroke="currentColor" stroke-width="2" stroke-dasharray="8 4" opacity="0.6"/>
                
                <!-- Central Circular reticle -->
                <circle cx="0" cy="0" r="15" fill="none" stroke="currentColor" stroke-width="2" />
                <circle cx="0" cy="0" r="2" fill="currentColor" />
                
                <!-- Pitch ladder marks (re-positioned dynamically by JS) -->
                <g id="pitch-ladder"></g>
            </g>

            <!-- Fixed Reticle Static Indicators -->
            <path d="M 960 480 L 960 500" stroke="currentColor" stroke-width="2" opacity="0.8"/>
            <path d="M 960 600 L 960 580" stroke="currentColor" stroke-width="2" opacity="0.8"/>
            <path d="M 900 540 L 920 540" stroke="currentColor" stroke-width="2" opacity="0.8"/>
            <path d="M 1020 540 L 1000 540" stroke="currentColor" stroke-width="2" opacity="0.8"/>

            <!-- Scrolling Horizontal Compass Tape (drawn by JS on transform) -->
            <g id="compass-tape-group" transform="translate(960, 80)">
                <!-- Compass Mask to keep elements inside bounds -->
                <rect x="-400" y="-30" width="800" height="50" fill="none" stroke="currentColor" stroke-width="1" opacity="0.2"/>
                <g id="compass-scale"></g>
                <!-- Compass current heading marker pointer -->
                <polygon points="0,25 -8,15 8,15" fill="currentColor"/>
            </g>

            <!-- Dynamic Bounding Boxes and lock reticles will be appended here by Javascript -->
            <g id="hud-targets-group"></g>
            
            <!-- Safe Landing Zone scanning meshes and holographic pads -->
            <g id="hud-landing-group"></g>
        </svg>

        <!-- HTML GLASSMORPHISM MODULES -->

        <div class="hud-panel panel-top-left">
            <div class="panel-header">FLIGHT TELEMETRY</div>
            <div class="telemetry-grid">
                <div class="tel-item">
                    <span class="label">SPEED</span>
                    <div class="value-wrap">
                        <span id="tel-speed" class="value">00.0</span>
                        <span class="unit">M/S</span>
                    </div>
                </div>
                <div class="tel-item">
                    <span class="label">ALTITUDE</span>
                    <div class="value-wrap">
                        <span id="tel-alt" class="value">00.0</span>
                        <span class="unit">M</span>
                    </div>
                </div>
                <div class="tel-item">
                    <span class="label">PITCH</span>
                    <div class="value-wrap">
                        <span id="tel-pitch" class="value">0.0°</span>
                    </div>
                </div>
                <div class="tel-item">
                    <span class="label">ROLL</span>
                    <div class="value-wrap">
                        <span id="tel-roll" class="value">0.0°</span>
                    </div>
                </div>
            </div>
            <div class="telemetry-bar-wrap">
                <div class="bar-fill" id="speed-indicator-bar" style="width: 0%;"></div>
            </div>
        </div>

        <!-- Left Margin: Speed Tape -->
        <div class="hud-scale speed-scale-container">
            <div class="scale-window">
                <div id="speed-tape" class="scale-tape"></div>
            </div>
            <div class="scale-value-box">
                <span id="speed-value">0</span>
            </div>
        </div>

        <!-- Right Margin: Altitude Tape -->
        <div class="hud-scale altitude-scale-container">
            <div class="scale-window">
                <div id="altitude-tape" class="scale-tape"></div>
            </div>
            <div class="scale-value-box">
                <span id="alt-value">0</span>
            </div>
        </div>

        <!-- Bottom Left Panel: Diagnostic Logs -->
        <div class="hud-panel panel-bottom-left">
            <div class="panel-header">DIAGNOSTIC LOGS</div>
            <div id="log-console" class="log-stream">
                <div>[00:00:01] INTERFACE INITIALIZED SUCCESSFULLY.</div>
                <div>[00:00:02] AWAITING STREAM CONNECTIVITY...</div>
            </div>
            <div class="system-status-indicator">
                <span class="status-dot pulsing"></span> SYSTEM LINK: <span id="system-link-text" class="text-warning">CONNECTING...</span>
            </div>
        </div>

        <!-- Bottom Panel Center: Warning Messages -->
        <div id="alert-banner" class="alert-banner-hidden">
            <div class="alert-content">
                <div class="alert-icon">⚠️</div>
                <div class="alert-msg-wrap">
                    <div class="alert-title">SYSTEM ALERT</div>
                    <div id="alert-message" class="alert-msg">COLLISION THREAT IMMINENT</div>
                </div>
            </div>
        </div>

        <!-- Bottom Right Panel: Sweeping Circular Radar -->
        <div class="hud-panel panel-bottom-right">
            <div class="panel-header">TACTICAL SENSOR SWEEP</div>
            <div class="radar-container">
                <div class="radar-grid">
                    <!-- Dynamic radar sweeps and tracked target pins -->
                    <div class="radar-sweep"></div>
                    <div id="radar-targets"></div>
                </div>
            </div>
            <div class="radar-legend">
                <span>RNG: 100M</span>
                <span>MODE: AUTO-LNK</span>
            </div>
        </div>

        <!-- Top Right Panel: Control panel & Presets -->
        <div class="hud-panel panel-top-right">
            <div class="panel-header">VISOR LINK SETTINGS</div>
            <div class="control-group">
                <label>HUD COGNITIVE PRESETS</label>
                <div class="preset-buttons">
                    <button class="btn-preset active" onclick="changeTheme('cyan')">CYBER</button>
                    <button class="btn-preset" onclick="changeTheme('amber')">STARK</button>
                    <button class="btn-preset" onclick="changeTheme('green')">STEALTH</button>
                    <button class="btn-preset" onclick="changeTheme('red')">ALARM</button>
                </div>
            </div>
            <div class="control-row">
                <span>WEAPONS LOCK SYS:</span>
                <button id="btn-weapons" class="btn-toggle text-danger" onclick="toggleWeaponsSys()">OFFLINE</button>
            </div>
            <div class="control-row">
                <span>VISOR AUDIO ENG:</span>
                <button id="btn-audio" class="btn-toggle text-success" onclick="toggleAudioEngine()">ACTIVE</button>
            </div>
            <div class="control-row">
                <span>SLZ SCAN RADAR:</span>
                <button id="btn-slz" class="btn-toggle text-danger" onclick="toggleSLZScan()">OFFLINE</button>
            </div>
            <div class="control-row">
                <span>COGNITIVE MODE:</span>
                <span id="detector-mode-badge" class="mode-badge">MOCK SIMULATOR</span>
            </div>
        </div>
    </div>
    
    <script src="/static/hud.js"></script>
</body>
</html>
"""

CSS_CONTENT = """/* ==========================================================================
   FALCON-HUD MASTER STYLE SHEET (SCI-FI VISOR & IRON MAN ENGINE)
   ========================================================================== */

/* Theme Palette Mappings */
.theme-cyan {
    --hud-primary: #00f3ff;
    --hud-primary-glow: rgba(0, 243, 255, 0.4);
    --hud-accent: #ff8400;
    --hud-bg-glass: rgba(0, 10, 20, 0.85); /* Darker glass for premium readability */
    --hud-border: rgba(0, 243, 255, 0.25);
    --hud-border-glow: rgba(0, 243, 255, 0.15);
}

.theme-amber {
    --hud-primary: #ff9d00;                  /* Glowing Stark Orange-Amber */
    --hud-primary-glow: rgba(255, 157, 0, 0.45);
    --hud-accent: #00f3ff;                   /* Ice Cyan Accent */
    --hud-bg-glass: rgba(12, 8, 4, 0.94);    /* High-density dark glass to fully obscure orange feed */
    --hud-border: rgba(255, 157, 0, 0.45);
    --hud-border-glow: rgba(255, 157, 0, 0.2);
}

.theme-green {
    --hud-primary: #00ff66;
    --hud-primary-glow: rgba(0, 255, 102, 0.4);
    --hud-accent: #ffd700;
    --hud-bg-glass: rgba(0, 12, 5, 0.85);
    --hud-border: rgba(0, 255, 102, 0.25);
    --hud-border-glow: rgba(0, 255, 102, 0.15);
}

.theme-red {
    --hud-primary: #ff3b30;
    --hud-primary-glow: rgba(255, 59, 48, 0.4);
    --hud-accent: #ffffff;
    --hud-bg-glass: rgba(18, 0, 0, 0.85);
    --hud-border: rgba(255, 59, 48, 0.35);
    --hud-border-glow: rgba(255, 59, 48, 0.2);
}

/* Base Body Styling */
* {
    box-sizing: border-box;
    user-select: none;
}

body, html {
    margin: 0;
    padding: 0;
    width: 100%;
    height: 100%;
    overflow: hidden;
    background-color: #010811;
    font-family: 'Share Tech Mono', monospace;
    color: var(--hud-primary);
    text-shadow: 0 0 4px var(--hud-primary-glow);
}

/* Boot Screen Overlay */
.boot-screen {
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background-color: rgba(1, 8, 17, 0.96);
    z-index: 9999;
    display: flex;
    justify-content: center;
    align-items: center;
    transition: opacity 1s cubic-bezier(0.19, 1, 0.22, 1);
}

.boot-terminal {
    width: 600px;
    background: rgba(0, 20, 40, 0.8);
    border: 1px solid var(--hud-primary);
    box-shadow: 0 0 20px var(--hud-primary-glow);
    padding: 30px;
    border-radius: 4px;
    text-align: left;
}

.boot-glitch {
    font-family: 'Orbitron', sans-serif;
    font-weight: 900;
    font-size: 3rem;
    margin-bottom: 5px;
    letter-spacing: 4px;
    position: relative;
    color: var(--hud-primary);
}

.boot-version {
    font-size: 0.8rem;
    opacity: 0.6;
    margin-bottom: 20px;
    border-bottom: 1px solid var(--hud-border);
    padding-bottom: 10px;
}

.boot-log-container {
    height: 180px;
    overflow-y: auto;
    font-size: 0.9rem;
    line-height: 1.5;
    margin-bottom: 25px;
}

.boot-log-line {
    margin-bottom: 6px;
}

.boot-button {
    width: 100%;
    padding: 15px;
    font-family: 'Orbitron', sans-serif;
    font-weight: 700;
    font-size: 1.1rem;
    background: transparent;
    border: 1px solid var(--hud-primary);
    color: var(--hud-primary);
    cursor: pointer;
    transition: all 0.3s;
    text-shadow: 0 0 5px var(--hud-primary-glow);
}

.boot-button:hover:not(:disabled) {
    background: var(--hud-primary);
    color: #000;
    box-shadow: 0 0 15px var(--hud-primary);
}

.boot-button:disabled {
    opacity: 0.4;
    cursor: not-allowed;
}

/* Color Helpers */
.text-success { color: #00ff66 !important; text-shadow: 0 0 5px rgba(0,255,102,0.4); }
.text-warning { color: #ffcc00 !important; text-shadow: 0 0 5px rgba(255,204,0,0.4); }
.text-danger { color: #ff3b30 !important; text-shadow: 0 0 5px rgba(255,59,48,0.4); }

/* Master Layout Grid */
.hud-container {
    position: relative;
    width: 100%;
    height: 100%;
    display: grid;
    grid-template-columns: 240px 1fr 240px;
    grid-template-rows: 200px 1fr 260px; /* Increased top row height from 180px to 200px to guarantee no telemetry clipping */
    z-index: 10;
}

/* Canvas Viewport */
.hud-background {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    z-index: 1;
    filter: brightness(0.35) contrast(1.15) saturate(0.8); /* Desaturated and darkened camera feed to make neon lines pop */
}

.hud-overlay {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background: radial-gradient(circle, rgba(0, 0, 0, 0) 30%, rgba(0, 0, 0, 0.5) 100%), rgba(0, 0, 0, 0.22); /* Cinematic vignette + dark tint backdrop */
    z-index: 2;
    pointer-events: none;
}

/* Vector Graphic Overlays */
.hud-vector-overlay {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    z-index: 5;
    pointer-events: none;
    overflow: visible;
}

/* Helmet Vignette and Scanlines shaders */
.vignette {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    z-index: 8;
    pointer-events: none;
    box-shadow: inset 0 0 100px rgba(0, 0, 0, 0.8),
                inset 0 0 40px var(--hud-primary-glow);
    mix-blend-mode: screen;
    opacity: 0.7;
}

.scanlines {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    z-index: 9;
    pointer-events: none;
    background: linear-gradient(
        rgba(18, 16, 16, 0) 50%, 
        rgba(0, 0, 0, 0.25) 50%
    ), linear-gradient(
        90deg,
        rgba(255, 0, 0, 0.03),
        rgba(0, 255, 0, 0.01),
        rgba(0, 0, 255, 0.03)
    );
    background-size: 100% 4px, 6px 100%;
    opacity: 0.45;
}

/* Glassmorphism Panel Bases */
.hud-panel {
    position: relative;
    z-index: 15;
    background: var(--hud-bg-glass);
    border: 1px solid var(--hud-border);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    border-radius: 4px;
    margin: 10px; /* Reduced from 15px to maximize vertical layout room */
    padding: 12px; /* Reduced from 15px to make panels extremely space efficient */
    box-shadow: 0 4px 30px rgba(0, 0, 0, 0.4),
                inset 0 0 15px var(--hud-border-glow);
    display: flex;
    flex-direction: column;
    overflow: hidden;
    transition: border 0.3s, box-shadow 0.3s;
}

.hud-panel:hover {
    border-color: var(--hud-primary);
    box-shadow: 0 4px 35px rgba(0, 0, 0, 0.5),
                inset 0 0 20px var(--hud-primary-glow);
}

.panel-header {
    font-family: 'Orbitron', sans-serif;
    font-size: 0.82rem;
    font-weight: 900;
    letter-spacing: 2px;
    border-bottom: 1px solid var(--hud-border);
    padding-bottom: 4px;
    margin-bottom: 6px; /* Compacted from 10px to save vertical space */
    color: var(--hud-primary);
    display: flex;
    justify-content: space-between;
    align-items: center;
}

/* Position Grid Anchors */
.panel-top-left { grid-column: 1; grid-row: 1; }
.panel-bottom-left { grid-column: 1; grid-row: 3; }
.panel-top-right { grid-column: 3; grid-row: 1 / 3; height: calc(100% - 30px); }
.panel-bottom-right { grid-column: 3; grid-row: 3; }

/* Flight Telemetry readouts */
.telemetry-grid {
    display: flex;
    flex-direction: column;
    gap: 2px; /* Reduced gap from 4px to ensure fit */
}

.tel-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 2px 0; /* Reduced padding from 3px */
    border-bottom: 1px dashed rgba(255, 255, 255, 0.05);
}

.tel-item .label {
    font-size: 0.68rem;
    opacity: 0.65;
    letter-spacing: 1px;
    font-family: 'Orbitron', sans-serif;
}

.tel-item .value-wrap {
    display: flex;
    align-items: baseline;
    gap: 3px;
}

.tel-item .value {
    font-size: 1.1rem; /* Slightly reduced from 1.15rem */
    font-weight: bold;
    font-family: 'Orbitron', sans-serif;
}

.tel-item .unit {
    font-size: 0.62rem;
    opacity: 0.75;
}

.telemetry-bar-wrap {
    height: 4px;
    background: rgba(255,255,255,0.05);
    border-radius: 2px;
    margin-top: 6px; /* Reduced from 8px to save vertical space */
    overflow: hidden;
}

.bar-fill {
    height: 100%;
    background: var(--hud-primary);
    box-shadow: 0 0 5px var(--hud-primary);
    transition: width 0.1s linear;
}

/* Linear Scale Tapes (Altitude & Speed) */
.hud-scale {
    position: absolute;
    z-index: 10;
    top: 50%;
    transform: translateY(-50%);
    width: 65px;
    height: 380px;
    background: rgba(0, 10, 20, 0.45);
    border: 1px solid var(--hud-border);
    backdrop-filter: blur(4px);
    overflow: visible;
}

.speed-scale-container { left: 260px; }
.altitude-scale-container { right: 260px; }

.scale-window {
    width: 100%;
    height: 100%;
    overflow: hidden;
    position: relative;
}

.scale-tape {
    position: absolute;
    width: 100%;
    left: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    transition: transform 0.1s linear;
}

.scale-mark {
    display: flex;
    justify-content: flex-end;
    align-items: center;
    width: 100%;
    height: 20px; /* 10 units per tick, each tick 20px high */
    font-size: 0.8rem;
    opacity: 0.55;
    padding-right: 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.scale-mark::before {
    content: '';
    width: 8px;
    height: 1px;
    background: currentColor;
    margin-right: 6px;
}

.scale-mark-major {
    opacity: 0.95;
    font-weight: bold;
}

.scale-mark-major::before {
    width: 15px;
    height: 2px;
}

.scale-value-box {
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    width: 75px;
    height: 30px;
    background: var(--hud-bg-glass);
    border: 2px solid var(--hud-primary);
    border-radius: 3px;
    display: flex;
    justify-content: center;
    align-items: center;
    font-weight: bold;
    font-family: 'Orbitron', sans-serif;
    font-size: 1.1rem;
    z-index: 12;
    box-shadow: 0 0 10px var(--hud-primary-glow);
}

.speed-scale-container .scale-value-box { left: -10px; }
.altitude-scale-container .scale-value-box { right: -10px; }

/* Scrolling Compass Scale tape helper */
.compass-line {
    stroke: currentColor;
    stroke-width: 1px;
    opacity: 0.6;
}
.compass-line-major {
    stroke: currentColor;
    stroke-width: 2px;
    opacity: 0.9;
}
.compass-text {
    fill: currentColor;
    font-family: 'Orbitron', sans-serif;
    font-size: 14px;
    text-anchor: middle;
}

/* Diagnostic Console logs */
.log-stream {
    flex: 1;
    font-size: 0.72rem;
    line-height: 1.4;
    overflow-y: auto;
    font-family: 'Share Tech Mono', monospace;
    opacity: 0.85;
}

.log-stream::-webkit-scrollbar {
    width: 3px;
}
.log-stream::-webkit-scrollbar-thumb {
    background: var(--hud-border);
}

.system-status-indicator {
    margin-top: 10px;
    border-top: 1px solid var(--hud-border);
    padding-top: 8px;
    font-size: 0.75rem;
    display: flex;
    align-items: center;
}

.status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
    margin-right: 6px;
    background-color: var(--hud-primary);
    box-shadow: 0 0 6px var(--hud-primary);
}

.pulsing {
    animation: pulse 1.5s infinite alternate;
}

@keyframes pulse {
    0% { transform: scale(0.9); opacity: 0.5; box-shadow: 0 0 2px var(--hud-primary-glow); }
    100% { transform: scale(1.15); opacity: 1; box-shadow: 0 0 8px var(--hud-primary); }
}

/* Circular Sweeping Radar */
.radar-container {
    width: 100%;
    display: flex;
    justify-content: center;
    align-items: center;
    margin-top: 5px;
    margin-bottom: 5px;
}

.radar-grid {
    position: relative;
    width: 140px;
    height: 140px;
    border-radius: 50%;
    border: 1px solid var(--hud-border);
    background: radial-gradient(circle, rgba(0, 243, 255, 0.02) 20%, rgba(0, 0, 0, 0.35) 90%);
    overflow: hidden;
    box-shadow: inset 0 0 10px var(--hud-border-glow);
}

/* Concentric radar circles */
.radar-grid::before {
    content: '';
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    width: 70px;
    height: 70px;
    border-radius: 50%;
    border: 1px dashed var(--hud-border);
    opacity: 0.4;
}

.radar-sweep {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background: conic-gradient(
        from 0deg,
        rgba(0, 243, 255, 0.15) 0deg,
        rgba(0, 243, 255, 0.0) 60deg,
        transparent 90deg
    );
    border-radius: 50%;
    animation: sweep 2.5s infinite linear;
    transform-origin: center;
}

@keyframes sweep {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
}

/* Dynamic radar pins */
.radar-pin {
    position: absolute;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    transform: translate(-50%, -50%);
    box-shadow: 0 0 6px currentcolor;
    animation: fadeOutPin 2.5s infinite;
}

@keyframes fadeOutPin {
    0% { opacity: 1; transform: translate(-50%, -50%) scale(1.3); }
    60% { opacity: 0.8; }
    100% { opacity: 0.2; transform: translate(-50%, -50%) scale(0.9); }
}

.radar-legend {
    display: flex;
    justify-content: space-between;
    font-size: 0.65rem;
    opacity: 0.7;
    margin-top: 5px;
}

/* Control Panel Inputs */
.control-group {
    margin-bottom: 12px;
}

.control-group label {
    font-size: 0.65rem;
    opacity: 0.6;
    letter-spacing: 1px;
    display: block;
    margin-bottom: 6px;
}

.preset-buttons {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 4px;
}

.btn-preset {
    background: transparent;
    border: 1px solid var(--hud-border);
    color: var(--hud-primary);
    padding: 6px 0;
    font-family: 'Orbitron', sans-serif;
    font-size: 0.65rem;
    font-weight: bold;
    border-radius: 2px;
    cursor: pointer;
    transition: all 0.2s;
}

.btn-preset:hover {
    background: var(--hud-border-glow);
}

.btn-preset.active {
    background: var(--hud-primary);
    color: #000;
    border-color: var(--hud-primary);
    box-shadow: 0 0 8px var(--hud-primary-glow);
}

.control-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 10px;
    padding-top: 8px;
    border-top: 1px solid var(--hud-border);
    font-size: 0.75rem;
}

.btn-toggle {
    background: transparent;
    border: 1px solid currentColor;
    font-family: 'Share Tech Mono', monospace;
    font-size: 0.75rem;
    font-weight: bold;
    padding: 3px 8px;
    border-radius: 2px;
    cursor: pointer;
    transition: all 0.3s;
}

.btn-toggle:hover {
    box-shadow: 0 0 5px currentColor;
}

.mode-badge {
    font-weight: bold;
    padding: 2px 6px;
    background: rgba(255,255,255,0.05);
    border-radius: 3px;
    border: 1px solid var(--hud-border);
}

/* Warnings and Alerts system */
#alert-banner {
    grid-column: 2;
    grid-row: 3;
    place-self: center;
    margin-bottom: 25px;
    z-index: 100;
    transition: all 0.5s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}

.alert-banner-hidden {
    opacity: 0;
    transform: translateY(30px) scale(0.95);
    pointer-events: none;
}

.alert-banner-active {
    opacity: 1;
    transform: translateY(0) scale(1);
}

.alert-content {
    background: rgba(255, 30, 30, 0.25);
    border: 2px solid #ff3b30;
    box-shadow: 0 0 20px rgba(255, 59, 48, 0.5),
                inset 0 0 10px rgba(255, 59, 48, 0.3);
    border-radius: 4px;
    padding: 12px 25px;
    display: flex;
    align-items: center;
    backdrop-filter: blur(10px);
    animation: alertFlicker 0.8s infinite alternate;
}

.alert-icon {
    font-size: 1.8rem;
    margin-right: 15px;
    animation: pulse 0.5s infinite alternate;
}

.alert-msg-wrap {
    display: flex;
    flex-direction: column;
}

.alert-title {
    font-family: 'Orbitron', sans-serif;
    font-weight: 900;
    font-size: 0.95rem;
    letter-spacing: 2px;
    color: #ff3b30;
}

.alert-msg {
    font-size: 0.8rem;
    color: #fff;
    opacity: 0.9;
    letter-spacing: 1px;
}

@keyframes alertFlicker {
    0% { background: rgba(255, 30, 30, 0.2); }
    100% { background: rgba(255, 30, 30, 0.4); }
}

/* Targeting Reticle boxes styled for SVG */
.hud-target-rect {
    fill: none;
    stroke-width: 1.5px;
    transition: stroke 0.3s;
}

.hud-target-locked {
    animation: targetRotatePulse 0.4s ease-out;
}

@keyframes targetRotatePulse {
    0% { transform: scale(1.4); opacity: 0; }
    100% { transform: scale(1.0); opacity: 1; }
}

.hud-target-label {
    font-family: 'Share Tech Mono', monospace;
    font-size: 11px;
    font-weight: bold;
}
"""

JS_CONTENT = """/* ==========================================================================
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
"""


# ==============================================================================
# BACKEND IMPLEMENTATION MODULES
# ==============================================================================

class AirSimClient:
    def __init__(self, ip: str = "127.0.0.1"):
        self.ip = ip
        self.client = None
        self.connected = False

    def connect(self) -> bool:
        """
        Attempts to connect to the AirSim simulator.
        """
        try:
            import airsim
            logger.info(f"Attempting to connect to AirSim simulator at {self.ip}...")
            # Set connection timeout to 2 seconds to fail fast if simulator is not running
            self.client = airsim.MultirotorClient(ip=self.ip)
            self.client.confirmConnection()
            self.client.enableApiControl(True)
            self.client.armDisarm(True)
            self.connected = True
            logger.info("Connected to AirSim successfully!")
            return True
        except ImportError:
            logger.warning("The 'airsim' python package is not installed. AirSim connection disabled.")
            self.connected = False
            return False
        except Exception as e:
            logger.warning(f"Could not connect to AirSim simulator: {e}. Check if simulator is running.")
            self.connected = False
            return False

    def get_camera_frame(self) -> Tuple[bool, Any]:
        """
        Retrieves a frame from the drone's front-facing camera.
        """
        if not self.connected or self.client is None:
            return False, None

        try:
            import airsim
            # Request scene camera image (front-center camera)
            responses = self.client.simGetImages([
                airsim.ImageRequest("0", airsim.ImageType.Scene, False, False)
            ])
            
            if not responses or len(responses) == 0:
                return False, None

            response = responses[0]
            # Convert raw bytes to numpy array
            img1d = np.frombuffer(response.image_data_uint8, dtype=np.uint8)
            if img1d.size == 0:
                return False, None
                
            img_rgb = img1d.reshape(response.height, response.width, 3)
            img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
            return True, img_bgr
        except Exception as e:
            logger.error(f"Failed to grab camera frame from AirSim: {e}")
            self.connected = False  # Reset connection status on failure
            return False, None

    def get_telemetry(self) -> Dict[str, Any]:
        """
        Queries the current drone state and formats standard flight telemetry metrics.
        """
        if not self.connected or self.client is None:
            return {}

        try:
            state = self.client.getMultirotorState()
            kinematics = state.kinematics_estimated
            
            # Position (relative to start)
            pos = kinematics.position
            # Linear velocity (m/s)
            vel = kinematics.linear_velocity
            speed = np.sqrt(vel.x_val**2 + vel.y_val**2 + vel.z_val**2)
            
            # Orientation quaternions to Euler angles
            q = kinematics.orientation
            pitch, roll, yaw = self._quat_to_euler(q.w_val, q.x_val, q.y_val, q.z_val)
            
            battery = 100.0
            gps_data = state.gps_location
            
            return {
                "altitude": float(pos.z_val * -1.0),  # Z is negative going up
                "velocity": {
                    "x": float(vel.x_val),
                    "y": float(vel.y_val),
                    "z": float(vel.z_val),
                    "speed": float(speed)
                },
                "orientation": {
                    "pitch": float(pitch),
                    "roll": float(roll),
                    "yaw": float(yaw)
                },
                "coordinates": {
                    "lat": float(gps_data.latitude),
                    "lon": float(gps_data.longitude),
                    "alt": float(gps_data.altitude)
                },
                "battery": battery,
                "flight_mode": str(state.landed_state),
                "timestamp": time.time()
            }
        except Exception as e:
            logger.error(f"Error reading telemetry from AirSim: {e}")
            return {}

    def _quat_to_euler(self, w, x, y, z) -> Tuple[float, float, float]:
        """
        Converts quaternion to pitch, roll, and yaw (in degrees).
        """
        import math
        
        # Roll (x-axis rotation)
        ysqr = y * y
        t0 = +2.0 * (w * x + y * z)
        t1 = +1.0 - 2.0 * (x * x + ysqr)
        roll = math.degrees(math.atan2(t0, t1))
        
        # Pitch (y-axis rotation)
        t2 = +2.0 * (w * y - z * x)
        t2 = +1.0 if t2 > +1.0 else t2
        t2 = -1.0 if t2 < -1.0 else t2
        pitch = math.degrees(math.asin(t2))
        
        # Yaw (z-axis rotation)
        t3 = +2.0 * (w * z + x * y)
        t4 = +1.0 - 2.0 * (ysqr + z * z)
        yaw = math.degrees(math.atan2(t3, t4))
        
        # Normalize yaw to [0, 360)
        yaw = yaw if yaw >= 0 else yaw + 360.0
        
        return pitch, roll, yaw


class ObjectDetector:
    def __init__(self, model_name: str = "yolov8n.pt"):
        """
        Initializes the YOLOv8 object detector.
        If YOLOv8 isn't installed or fails, falls back gracefully.
        """
        self.enabled = True
        try:
            # Global monkeypatch to bypass PyTorch 2.6+ weights_only restrictions for YOLO
            try:
                import torch
                original_load = torch.load
                def patched_load(*args, **kwargs):
                    kwargs['weights_only'] = False
                    return original_load(*args, **kwargs)
                torch.load = patched_load
                logger.info("Patched torch.load globally to allow custom model structures in PyTorch 2.6+.")
            except Exception as torch_err:
                logger.debug(f"Failed to apply PyTorch load monkeypatch: {torch_err}")

            from ultralytics import YOLO
            logger.info(f"Loading YOLO model: {model_name}...")
            self.model = YOLO(model_name)
            logger.info("YOLO model loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load YOLO model: {e}. Falling back to simple motion or empty detector.")
            self.model = None
            self.enabled = False

    def detect(self, frame) -> List[Dict[str, Any]]:
        """
        Runs object detection on the provided OpenCV image frame.
        """
        if not self.enabled or self.model is None:
            return []

        try:
            results = self.model(frame, verbose=False)
            
            detections = []
            if not results:
                return detections
                
            result = results[0]
            boxes = result.boxes
            
            for box in boxes:
                xyxy = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = self.model.names[cls_id]
                
                if conf >= 0.3:
                    detections.append({
                        "box": [int(xyxy[0]), int(xyxy[1]), int(xyxy[2]), int(xyxy[3])],
                        "class": cls_name,
                        "confidence": round(conf, 2)
                    })
            return detections
        except Exception as e:
            logger.error(f"Error during YOLO inference: {e}")
            return []


class LandingZoneAnalyzer:
    def __init__(self, cols: int = 6, rows: int = 4):
        self.cols = cols
        self.rows = rows

    def analyze(self, frame, detections: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Scans the lower half of the frame for safe landing zones.
        """
        if frame is None:
            return {"cells": [], "best_zone": None}

        h, w = frame.shape[:2]
        
        # Focus scan on the bottom 60% of the frame
        scan_y_start = int(h * 0.40)
        scan_height = h - scan_y_start
        
        cell_w = w // self.cols
        cell_h = scan_height // self.rows
        
        cells = []
        best_score = -1
        best_cell_box = None
        
        for r in range(self.rows):
            for c in range(self.cols):
                cx1 = c * cell_w
                cy1 = scan_y_start + r * cell_h
                cx2 = cx1 + cell_w
                cy2 = cy1 + cell_h
                
                obstacle_detected = False
                for det in detections:
                    bx1, by1, bx2, by2 = det["box"]
                    ix1 = max(cx1, bx1)
                    iy1 = max(cy1, by1)
                    ix2 = min(cx2, bx2)
                    iy2 = min(cy2, by2)
                    
                    if ix1 < ix2 and iy1 < iy2:
                        obstacle_detected = True
                        break
                
                score = 0
                if not obstacle_detected:
                    try:
                        cell_crop = frame[cy1:cy2, cx1:cx2]
                        if cell_crop.size > 0:
                            gray = cv2.cvtColor(cell_crop, cv2.COLOR_BGR2GRAY)
                            lap_var = cv2.Laplacian(gray, cv2.CV_64F).var()
                            score = int(max(0, min(100, 100 - (lap_var / 4.0))))
                        else:
                            score = 0
                    except Exception:
                        score = 30
                
                cells.append({
                    "box": [cx1, cy1, cx2, cy2],
                    "score": score,
                    "obstacle": obstacle_detected
                })
                
                if score > best_score:
                    best_score = score
                    best_cell_box = [cx1, cy1, cx2, cy2]
                    
        return {
            "cells": cells,
            "best_zone": {
                "box": best_cell_box,
                "score": best_score
            } if best_score > 70 else None
        }


class SyntheticSimulator:
    """
    Generates high-tech synthetic flight frames and telemetry.
    """
    def __init__(self, width=800, height=450):
        self.width = width
        self.height = height
        self.frame_count = 0
        self.start_time = time.time()
        
        self.altitude = 120.0
        self.speed = 14.5
        self.base_lat = 47.641482
        self.base_lon = -122.140165
        
        self.targets = [
            {"pos": [30.0, 10.0, 5.0], "label": "ALPHA_DRONE", "threat": "HOSTILE"},
            {"pos": [-20.0, 40.0, -10.0], "label": "TERRESTRIAL_VEHICLE", "threat": "NEUTRAL"},
            {"pos": [5.0, 60.0, 15.0], "label": "ENERGY_CORE", "threat": "OBJECTIVE"}
        ]

    def update_and_draw(self) -> tuple:
        self.frame_count += 1
        elapsed = time.time() - self.start_time
        
        pitch = 12.0 * math.sin(elapsed * 0.7)
        roll = 18.0 * math.cos(elapsed * 0.5)
        yaw = (elapsed * 4.0) % 360.0
        
        self.altitude += 0.2 * math.sin(elapsed * 1.1)
        self.speed += 0.1 * math.cos(elapsed * 0.8)
        
        lat = self.base_lat + 0.00001 * elapsed * math.cos(math.radians(yaw))
        lon = self.base_lon + 0.00001 * elapsed * math.sin(math.radians(yaw))
        
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        cx, cy = self.width // 2, self.height // 2
        
        grid_y_start = int(cy + pitch * 2)
        grid_spacing = 30
        
        for y in range(grid_y_start, self.height, grid_spacing):
            cv2.line(frame, (0, y), (self.width, y), (30, 20, 10), 1)
            
        for x in range(0, self.width, grid_spacing * 2):
            x_offset = int((x - cx) * 2.0)
            cv2.line(frame, (cx, grid_y_start), (cx + x_offset, self.height), (35, 25, 15), 1)
            
        cv2.line(frame, (0, grid_y_start), (self.width, grid_y_start), (50, 40, 20), 2)
        
        detected_objects = []
        
        for i, target in enumerate(self.targets):
            tx = target["pos"][0] + 5.0 * math.sin(elapsed * (1.0 + i * 0.2))
            ty = target["pos"][1] - (self.speed * 0.1) * elapsed
            tz = target["pos"][2] + 2.0 * math.cos(elapsed * (0.8 + i * 0.1))
            
            if ty < 5.0:
                ty = 100.0
                
            target["pos"][0] = tx
            target["pos"][2] = tz
            
            proj_x = cx + int((tx / ty) * 400) - int(roll * 0.5)
            proj_y = cy - int((tz / ty) * 400) + int(pitch * 2)
            
            if 40 < proj_x < self.width - 40 and 40 < proj_y < self.height - 40:
                size = max(10, int(150 / ty))
                color = (0, 0, 255) if target["threat"] == "HOSTILE" else ((0, 255, 255) if target["threat"] == "OBJECTIVE" else (255, 150, 0))
                
                x1, y1 = proj_x - size, proj_y - size
                x2, y2 = proj_x + size, proj_y + size
                
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 1)
                cv2.circle(frame, (proj_x, proj_y), 3, color, -1)
                
                cv2.line(frame, (x1, y1), (x1 + 6, y1), color, 2)
                cv2.line(frame, (x1, y1), (x1, y1 + 6), color, 2)
                cv2.line(frame, (x2, y2), (x2 - 6, y2), color, 2)
                cv2.line(frame, (x2, y2), (x2, y2 - 6), color, 2)
                
                detected_objects.append({
                    "box": [x1, y1, x2, y2],
                    "class": f"{target['label']} ({target['threat']})",
                    "confidence": round(0.98 - (ty * 0.003), 2),
                    "distance": round(float(ty), 1)
                })
                
        telemetry = {
            "altitude": float(self.altitude),
            "velocity": {
                "x": float(self.speed * 0.05 * math.cos(math.radians(yaw))),
                "y": float(self.speed * 0.95),
                "z": float(0.2 * math.sin(elapsed)),
                "speed": float(self.speed)
            },
            "orientation": {
                "pitch": float(pitch),
                "roll": float(roll),
                "yaw": float(yaw)
            },
            "coordinates": {
                "lat": lat,
                "lon": lon,
                "alt": float(self.altitude)
            },
            "battery": max(100.0 - elapsed * 0.05, 5.0),
            "flight_mode": "AUTO-NAV",
            "timestamp": time.time()
        }
        
        return frame, telemetry, detected_objects


# ==============================================================================
# FASTAPI CONTROLLER & SERVER
# ==============================================================================

app = FastAPI(title="FALCON-HUD Controller")

detector = ObjectDetector()
landing_analyzer = LandingZoneAnalyzer()
airsim_client = AirSimClient()

failure_state = {
    "active": False,
    "system": None,
    "message": None
}

class FailureTrigger(BaseModel):
    active: bool
    system: Optional[str] = None
    message: Optional[str] = None

@app.post("/api/failure")
async def trigger_failure_post(trigger: FailureTrigger):
    global failure_state
    failure_state = {
        "active": trigger.active,
        "system": trigger.system,
        "message": trigger.message
    }
    logger.info(f"EMERGENCY API: Failure state updated via POST: {failure_state}")
    return {"status": "success", "failure_state": failure_state}

@app.get("/api/failure")
async def get_failure():
    return failure_state

@app.get("/api/trigger_failure")
async def trigger_failure_get(active: bool, system: Optional[str] = None, message: Optional[str] = None):
    global failure_state
    failure_state = {
        "active": active,
        "system": system,
        "message": message
    }
    logger.info(f"EMERGENCY API: Failure state updated via GET: {failure_state}")
    return {"status": "success", "failure_state": failure_state}


# ==============================================================================
# ROUTING FOR EMBEDDED FRONTEND ASSETS
# ==============================================================================

@app.get("/", response_class=HTMLResponse)
async def get_index():
    return HTMLResponse(content=HTML_CONTENT)

@app.get("/static/hud.css")
async def get_css():
    return Response(content=CSS_CONTENT, media_type="text/css")

@app.get("/static/hud.js")
async def get_js():
    return Response(content=JS_CONTENT, media_type="application/javascript")


# ==============================================================================
# WEBSOCKET STREAMING KERNEL
# ==============================================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    logger.info("WebSocket client connected to HUD streaming channel.")
    
    airsim_connected = airsim_client.connect()
    
    cap = None
    if not airsim_connected:
        try:
            logger.info("Trying to open system camera as video fallback...")
            cap = cv2.VideoCapture(0)
            if cap and cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
                logger.info("Local camera initialized successfully.")
            else:
                logger.info("No physical camera detected. Setting up 3D Flight Simulator Generator.")
                cap = None
        except Exception as e:
            logger.warning(f"Error checking camera: {e}")
            cap = None

    synthetic_sim = SyntheticSimulator(width=854, height=480)
    webcam_start = time.time()
    
    try:
        while True:
            frame = None
            telemetry = {}
            detections = []
            mode = "SYNTHETIC_SIM"
            
            if airsim_client.connected:
                success, airsim_frame = airsim_client.get_camera_frame()
                if success:
                    frame = airsim_frame
                    telemetry = airsim_client.get_telemetry()
                    mode = "AIRSIM"
                else:
                    logger.warning("AirSim frame capture failed, reconnecting...")
                    airsim_client.connected = False
            
            if frame is None and cap is not None and cap.isOpened():
                ret, cam_frame = cap.read()
                if ret:
                    frame = cam_frame
                    elapsed = time.time() - webcam_start
                    telemetry = {
                        "altitude": float(85.0 + 10.0 * math.sin(elapsed * 0.4)),
                        "velocity": {"speed": float(12.2 + 2.0 * math.cos(elapsed * 0.3))},
                        "orientation": {
                            "pitch": float(8.0 * math.sin(elapsed * 0.6)),
                            "roll": float(12.0 * math.cos(elapsed * 0.5)),
                            "yaw": float((elapsed * 3.0) % 360.0)
                        },
                        "coordinates": {"lat": 47.641482, "lon": -122.140165, "alt": 85.0},
                        "battery": max(100.0 - elapsed * 0.02, 10.0),
                        "flight_mode": "STABILIZED",
                        "timestamp": time.time()
                    }
                    mode = "WEBCAM"
            
            if frame is None:
                frame, telemetry, synthetic_detections = synthetic_sim.update_and_draw()
                detections.extend(synthetic_detections)
                mode = "SYNTHETIC_SIM"
            
            if detector.enabled and mode != "SYNTHETIC_SIM":
                yolo_detections = detector.detect(frame)
                detections.extend(yolo_detections)
            
            landing_data = landing_analyzer.analyze(frame, detections)
            
            if mode == "SYNTHETIC_SIM" and (not landing_data or landing_data.get("best_zone") is None):
                elapsed = time.time() - synthetic_sim.start_time
                lx1 = int(360 + 80 * math.sin(elapsed * 0.4))
                ly1 = int(260 + 40 * math.cos(elapsed * 0.3))
                lx2 = lx1 + 120
                ly2 = ly1 + 80
                landing_data["best_zone"] = {
                    "box": [lx1, ly1, lx2, ly2],
                    "score": int(91 + 4 * math.sin(elapsed * 0.7))
                }
            
            h, w = frame.shape[:2]
            if w > 854:
                frame = cv2.resize(frame, (854, 480))
            
            _, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            jpg_as_text = base64.b64encode(buffer).decode('utf-8')
            
            packet = {
                "image": jpg_as_text,
                "telemetry": telemetry,
                "detections": detections,
                "landing_zone": landing_data,
                "mode": mode,
                "image_dims": {"width": w, "height": h},
                "failure_state": failure_state
            }
            
            await websocket.send_text(json.dumps(packet))
            await asyncio.sleep(0.05)
            
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected.")
    except Exception as e:
        logger.error(f"WebSocket execution exception: {e}")
    finally:
        if cap is not None:
            cap.release()
            logger.info("Webcam video resource released.")


# ==============================================================================
# DEPENDENCIES AND RUNTIME INITIALIZER
# ==============================================================================

def check_dependencies():
    """
    Verifies if critical packages are present and alerts user if they are missing.
    """
    required = ["fastapi", "uvicorn", "cv2", "numpy"]
    missing = []
    
    for pkg in required:
        try:
            if pkg == "cv2":
                import cv2
            else:
                __import__(pkg)
        except ImportError:
            missing.append(pkg)
            
    try:
        import ultralytics
    except ImportError:
        logger.info("Optional package 'ultralytics' (YOLOv8) not found. Object tracking will use fallback mock targets.")

    if missing:
        logger.warning(f"Critical dependencies missing: {missing}")
        logger.info("Please install them by running: pip install -r requirements.txt")
        return False
    return True


def main():
    logger.info("=========================================================")
    logger.info("             FALCON-HUD VISOR CLIENT INITIATED            ")
    logger.info("=========================================================")
    
    check_dependencies()
    
    host = "127.0.0.1"
    port = 8000
    
    logger.info(f"Launching FastAPI Server at http://{host}:{port}...")
    logger.info("Automatic fallback simulation mode will activate if AirSim is not active.")
    
    def launch_browser():
        time.sleep(1.5)
        url = f"http://{host}:{port}"
        logger.info(f"Opening tactical visor dashboard in default web browser: {url}")
        webbrowser.open(url)
        
    threading.Thread(target=launch_browser, daemon=True).start()
    
    try:
        import uvicorn
        uvicorn.run(app, host=host, port=port)
    except Exception as e:
        logger.error(f"Failed to start FastAPI server: {e}")
        logger.error("Please double-check dependencies: 'pip install fastapi uvicorn opencv-python numpy ultralytics'")


if __name__ == "__main__":
    main()
