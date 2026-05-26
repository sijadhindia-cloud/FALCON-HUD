import time
import numpy as np
import cv2
import logging
from typing import Dict, Any, Tuple

logger = logging.getLogger("AirSimClient")

class AirSimClient:
    def __init__(self, ip: str = "127.0.0.1"):
        self.ip = ip
        self.client = None
        self.connected = False

    def connect(self) -> bool:
        """
        Attempts to connect to the AirSim simulator.
        Returns True if successful, False otherwise.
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
        Returns (success_flag, image_numpy)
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
            # AirSim returns RGB, convert to BGR for OpenCV standard handling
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
            # Query state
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
            
            # Simulated battery and system metrics since AirSim telemetry varies
            battery = 100.0  # AirSim doesn't expose standard battery easily
            gps_data = state.gps_location
            
            return {
                "altitude": float(pos.z_val * -1.0),  # In NED coordinate space, Z is negative going up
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
