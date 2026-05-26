import cv2
import logging
from typing import List, Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Detector")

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
        Returns a list of dicts with keys: 'box', 'class', 'confidence'
        """
        if not self.enabled or self.model is None:
            return []

        try:
            # Run inference; verbose=False disables spamming console output
            results = self.model(frame, verbose=False)
            
            detections = []
            if not results:
                return detections
                
            result = results[0]
            boxes = result.boxes
            
            for box in boxes:
                # Get coordinates [x1, y1, x2, y2]
                xyxy = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = self.model.names[cls_id]
                
                # Check confidence threshold (e.g. 0.3)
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
        Evaluates texture roughness (edge density) and object obstacle overlaps.
        """
        if frame is None:
            return {"cells": [], "best_zone": None}

        h, w = frame.shape[:2]
        
        # Focus scan on the bottom 60% of the frame (where the ground usually is)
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
                
                # 1. Check if this cell overlaps with any YOLO object detections
                obstacle_detected = False
                for det in detections:
                    bx1, by1, bx2, by2 = det["box"]
                    # Calculate intersection box
                    ix1 = max(cx1, bx1)
                    iy1 = max(cy1, by1)
                    ix2 = min(cx2, bx2)
                    iy2 = min(cy2, by2)
                    
                    if ix1 < ix2 and iy1 < iy2:
                        # Intersection area exists
                        obstacle_detected = True
                        break
                
                score = 0
                if not obstacle_detected:
                    # 2. Analyze surface texture (flatness heuristic) using Laplacian Variance
                    try:
                        cell_crop = frame[cy1:cy2, cx1:cx2]
                        if cell_crop.size > 0:
                            gray = cv2.cvtColor(cell_crop, cv2.COLOR_BGR2GRAY)
                            # Laplacian variance: smooth = low variance, textured/rough = high variance
                            lap_var = cv2.Laplacian(gray, cv2.CV_64F).var()
                            
                            # Calibrate score: 0 is rough, 100 is perfectly flat.
                            # Normal grass/runways have lap_var in [10, 80]
                            # Forests/complex bushes have lap_var > 300
                            score = int(max(0, min(100, 100 - (lap_var / 4.0))))
                        else:
                            score = 0
                    except Exception:
                        score = 30  # basic safe fallback if OpenCV fails
                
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
