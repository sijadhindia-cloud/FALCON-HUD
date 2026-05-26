import os
import cv2
import json
import base64
import math
import time
import asyncio
import logging
import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from typing import List

# Import our custom modules
from backend.detector import ObjectDetector, LandingZoneAnalyzer
from backend.airsim_client import AirSimClient

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("HUDServer")

app = FastAPI(title="FALCON-HUD Controller")

# Global clients
detector = ObjectDetector()
landing_analyzer = LandingZoneAnalyzer()
airsim_client = AirSimClient()

# Global failure trigger state for Streamlit/AirSim integration
failure_state = {
    "active": False,
    "system": None,
    "message": None
}

from pydantic import BaseModel
from typing import Optional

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


# Path configuration
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

# Mount frontend static files
if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

@app.get("/", response_class=HTMLResponse)
async def get_index():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h2>Frontend index.html not found!</h2>")

class SyntheticSimulator:
    """
    Generates high-tech synthetic flight frames and telemetry.
    Simulates fly-throughs with moving grids, horizons, and high-tech targets.
    """
    def __init__(self, width=800, height=450):
        self.width = width
        self.height = height
        self.frame_count = 0
        self.start_time = time.time()
        
        # Simulated drone states
        self.altitude = 120.0
        self.speed = 14.5
        self.base_lat = 47.641482
        self.base_lon = -122.140165
        
        # 3D Synthetic targets [X, Y, Z, label] (relative to drone)
        self.targets = [
            {"pos": [30.0, 10.0, 5.0], "label": "ALPHA_DRONE", "threat": "HOSTILE"},
            {"pos": [-20.0, 40.0, -10.0], "label": "TERRESTRIAL_VEHICLE", "threat": "NEUTRAL"},
            {"pos": [5.0, 60.0, 15.0], "label": "ENERGY_CORE", "threat": "OBJECTIVE"}
        ]

    def update_and_draw(self) -> tuple:
        self.frame_count += 1
        elapsed = time.time() - self.start_time
        
        # 1. Synthesize gorgeous, cinematic flight telemetry
        pitch = 12.0 * math.sin(elapsed * 0.7)  # smooth oscillation
        roll = 18.0 * math.cos(elapsed * 0.5)
        yaw = (elapsed * 4.0) % 360.0          # slow turning compass
        
        # Modify speed and altitude slightly based on controls
        self.altitude += 0.2 * math.sin(elapsed * 1.1)
        self.speed += 0.1 * math.cos(elapsed * 0.8)
        
        # Travel coordinates
        lat = self.base_lat + 0.00001 * elapsed * math.cos(math.radians(yaw))
        lon = self.base_lon + 0.00001 * elapsed * math.sin(math.radians(yaw))
        
        # Draw base frame (dark, high-tech grid)
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        
        # Background space aesthetic (vignette/gradient)
        # We can draw nice vector elements on the frame directly
        cx, cy = self.width // 2, self.height // 2
        
        # Draw a moving mesh ground grid (Sci-Fi flight simulator feeling!)
        grid_y_start = int(cy + pitch * 2)
        grid_spacing = 30
        phase = int((elapsed * self.speed * 10) % grid_spacing)
        
        # Draw grid lines converging to horizon perspective
        for y in range(grid_y_start, self.height, grid_spacing):
            cv2.line(frame, (0, y), (self.width, y), (30, 20, 10), 1)  # dark blue/purple lines
            
        for x in range(0, self.width, grid_spacing * 2):
            # Angular grid lines radiating outwards
            x_offset = int((x - cx) * 2.0)
            cv2.line(frame, (cx, grid_y_start), (cx + x_offset, self.height), (35, 25, 15), 1)
            
        # Draw ground grid lines horizon divider
        cv2.line(frame, (0, grid_y_start), (self.width, grid_y_start), (50, 40, 20), 2)
        
        # 2. Draw mock objects onto the camera feed and capture their projected coordinates
        detected_objects = []
        
        for i, target in enumerate(self.targets):
            # Update targets positions to make them fly around
            tx = target["pos"][0] + 5.0 * math.sin(elapsed * (1.0 + i * 0.2))
            ty = target["pos"][1] - (self.speed * 0.1) * elapsed  # moving towards drone
            tz = target["pos"][2] + 2.0 * math.cos(elapsed * (0.8 + i * 0.1))
            
            # Wrap targets around so they stay visible
            if ty < 5.0:
                ty = 100.0
                
            # Keep tracks persistent
            target["pos"][0] = tx
            target["pos"][2] = tz
            
            # Projection calculation (simple pinhole camera approximation)
            # Screen projection coordinates
            proj_x = cx + int((tx / ty) * 400) - int(roll * 0.5)
            proj_y = cy - int((tz / ty) * 400) + int(pitch * 2)
            
            # If target is inside frame view, draw it and add detection entry
            if 40 < proj_x < self.width - 40 and 40 < proj_y < self.height - 40:
                # Size scales inversely with distance
                size = max(10, int(150 / ty))
                
                # Draw high-tech synthetic target (e.g. wireframe octahedron/hexagon)
                color = (0, 0, 255) if target["threat"] == "HOSTILE" else ((0, 255, 255) if target["threat"] == "OBJECTIVE" else (255, 150, 0))
                
                # Bounding box
                x1, y1 = proj_x - size, proj_y - size
                x2, y2 = proj_x + size, proj_y + size
                
                # Draw synthetic wireframe target
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 1)
                cv2.circle(frame, (proj_x, proj_y), 3, color, -1)
                
                # Label box corners
                cv2.line(frame, (x1, y1), (x1 + 6, y1), color, 2)
                cv2.line(frame, (x1, y1), (x1, y1 + 6), color, 2)
                cv2.line(frame, (x2, y2), (x2 - 6, y2), color, 2)
                cv2.line(frame, (x2, y2), (x2, y2 - 6), color, 2)
                
                # Save coordinate information (normalized for HUD frontend scaling)
                detected_objects.append({
                    "box": [x1, y1, x2, y2],
                    "class": f"{target['label']} ({target['threat']})",
                    "confidence": round(0.98 - (ty * 0.003), 2),
                    "distance": round(float(ty), 1)  # send calculated distance
                })
                
        # Send synthetic telemetry pack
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


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    logger.info("WebSocket client connected to HUD streaming channel.")
    
    # Try connecting to AirSim client
    airsim_connected = airsim_client.connect()
    
    # Check if a physical camera is available as a second tier fallback
    cap = None
    if not airsim_connected:
        try:
            logger.info("Trying to open system camera as video fallback...")
            cap = cv2.VideoCapture(0)
            if cap and cap.isOpened():
                # Set lower resolution for performance
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
                logger.info("Local camera initialized successfully.")
            else:
                logger.info("No physical camera detected. Setting up 3D Flight Simulator Generator.")
                cap = None
        except Exception as e:
            logger.warning(f"Error checking camera: {e}")
            cap = None

    # Instantiate our premium synthetic environment generator
    synthetic_sim = SyntheticSimulator(width=854, height=480)
    
    # Simple simulated metrics if using web camera
    webcam_start = time.time()
    
    try:
        while True:
            frame = None
            telemetry = {}
            detections = []
            mode = "SYNTHETIC_SIM"
            
            # --- PHASE 1: FRAME RETRIEVAL & TELEMETRY ASSEMBLY ---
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
                    # Generate realistic telemetry curves for web camera feed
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
            
            # Perfect fallback: 3D synthetic moving grid flight simulator
            if frame is None:
                frame, telemetry, synthetic_detections = synthetic_sim.update_and_draw()
                detections.extend(synthetic_detections)
                mode = "SYNTHETIC_SIM"
            
            # --- PHASE 2: RUN DEPLOYED AI OBJECT DETECTION & SAFE LANDING SCAN ---
            # Run YOLO detector on the frame (Webcam or AirSim feed)
            if detector.enabled and mode != "SYNTHETIC_SIM":
                # Detect people, cars, etc. on actual camera streams
                yolo_detections = detector.detect(frame)
                detections.extend(yolo_detections)
            
            # Run Safe Landing Zone (SLZ) analyzer on the captured frame and dynamic obstacles
            landing_data = landing_analyzer.analyze(frame, detections)
            
            # If in synthetic mode, ensure we mock a solid, dynamic safe landing pad lock-on
            if mode == "SYNTHETIC_SIM" and (not landing_data or landing_data.get("best_zone") is None):
                elapsed = time.time() - synthetic_sim.start_time
                # Animate a smooth wandering safe landing zone that drifts across the lower grid
                lx1 = int(360 + 80 * math.sin(elapsed * 0.4))
                ly1 = int(260 + 40 * math.cos(elapsed * 0.3))
                lx2 = lx1 + 120
                ly2 = ly1 + 80
                landing_data["best_zone"] = {
                    "box": [lx1, ly1, lx2, ly2],
                    "score": int(91 + 4 * math.sin(elapsed * 0.7))
                }
            
            # --- PHASE 3: COMPRESS & STREAM OVER WEBSOCKET ---
            # Downsample frame if too large for bandwidth optimization
            h, w = frame.shape[:2]
            if w > 854:
                frame = cv2.resize(frame, (854, 480))
            
            # Compress to JPEG
            _, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            
            # Convert to base64 string
            jpg_as_text = base64.b64encode(buffer).decode('utf-8')
            
            # Construct standard socket packet
            packet = {
                "image": jpg_as_text,
                "telemetry": telemetry,
                "detections": detections,
                "landing_zone": landing_data,
                "mode": mode,
                "image_dims": {"width": w, "height": h},
                "failure_state": failure_state
            }
            
            # Send to web frontend
            await websocket.send_text(json.dumps(packet))
            
            # Target 20 FPS (approx 50ms) to ensure smooth animations without CPU throttling
            await asyncio.sleep(0.05)
            
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected.")
    except Exception as e:
        logger.error(f"WebSocket execution exception: {e}")
    finally:
        if cap is not None:
            cap.release()
            logger.info("Webcam video resource released.")
            
if __name__ == "__main__":
    import uvicorn
    # Port 8000, serve all interfaces
    uvicorn.run("backend.server import app", host="127.0.0.1", port=8000, reload=False)
