import os
import sys
import subprocess
import time
import webbrowser
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Launcher")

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
            
    # Check ultralytics separately since it is optional for fallback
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
    
    # Check dependencies but don't prevent starting; let FastAPI error output guide them if needed
    check_dependencies()
    
    # Port to run uvicorn on
    host = "127.0.0.1"
    port = 8000
    
    logger.info(f"Launching FastAPI Server at http://{host}:{port}...")
    logger.info("Automatic fallback simulation mode will activate if AirSim is not active.")
    
    # Open default system web browser shortly after startup
    def launch_browser():
        time.sleep(1.5) # Wait for server to bind port
        url = f"http://{host}:{port}"
        logger.info(f"Opening tactical visor dashboard in default web browser: {url}")
        webbrowser.open(url)
        
    # Start browser loop asynchronously using a thread since server.run blocks
    import threading
    threading.Thread(target=launch_browser, daemon=True).start()
    
    # Boot server using Uvicorn
    try:
        import uvicorn
        uvicorn.run("backend.server:app", host=host, port=port, reload=False)
    except Exception as e:
        logger.error(f"Failed to start FastAPI server: {e}")
        logger.error("Please double-check dependencies: 'pip install fastapi uvicorn opencv-python numpy ultralytics'")

if __name__ == "__main__":
    main()
