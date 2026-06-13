import cv2
import numpy as np
import time
import math

class SensorFusionAI:
    def __init__(self, node_id="0"):
        self.node_id = node_id
        
        # State tracking for delta triggers
        self.last_pressure = None
        self.last_dist = None
        self.last_impact_time = 0
        self.last_storm_time = 0
        self.last_landing_time = 0
        
        # Buffers for Smoothing
        self.crater_history = [] # List of (x, y, r)
        self.smooth_crater = None # Smoothed (x, y, r)
        
    def process(self, frame, telemetry_env, telemetry_kinematics):
        """
        Takes local webcam frame + ESP32 JSON telemetry mapping.
        Returns a detected anomaly string, or None.
        """
        if frame is None:
            return None
            
        current_time = time.time()
        
        # 1. DUST STORM: Red channel dominance (R > 40% of total)
        if self._detect_dust_storm(frame):
            if current_time - self.last_storm_time > 5.0:
                self.last_storm_time = current_time
                return "ANOMALY: DUST STORM INBOUND"
                
        # 2. ICE/WATER: High brightness/low saturation mask (V > 200)
        if self._detect_ice_deposits(frame):
            if current_time - self.last_impact_time > 5.0: 
                self.last_impact_time = current_time
                return "ANOMALY: WATER ICE DETECTED"

        # 3. CRATERS: HoughCircles transform + Smoothing
        if self._detect_craters(frame):
            if current_time - self.last_landing_time > 5.0:
                self.last_landing_time = current_time
                return "ANOMALY: GEOLOGICAL FORMATION (CRATER)"

        return None
        
    def _detect_dust_storm(self, frame):
        """Red channel dominance (>40% of total luminosity)."""
        # Split BGR
        b, g, r = cv2.split(frame)
        
        # Calculate means
        r_mean = np.mean(r)
        g_mean = np.mean(g)
        b_mean = np.mean(b)
        
        total = r_mean + g_mean + b_mean
        if total == 0: return False
        
        # Red dominance: Red should be > 40% of the total intensity
        red_ratio = r_mean / total
        return red_ratio > 0.40
        
    def _detect_ice_deposits(self, frame):
        """High brightness (V > 200) mask."""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        s_channel = hsv[:,:,1]
        v_channel = hsv[:,:,2]
        
        # Threshold for high brightness (V > 200) AND low saturation (S < 60)
        mask = cv2.bitwise_and(cv2.inRange(v_channel, 200, 255), cv2.inRange(s_channel, 0, 60))
        
        # Find clusters (contours)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        for cnt in contours:
            if cv2.contourArea(cnt) > 800: # Threshold for detection
                return True
        return False

    def _detect_craters(self, frame):
        """HoughCircles transform with coordinate smoothing to stop flicker."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blurred = cv2.medianBlur(gray, 7)
        
        circles = cv2.HoughCircles(
            blurred, 
            cv2.HOUGH_GRADIENT, 
            dp=1.2, 
            minDist=150,
            param1=50, 
            param2=35, 
            minRadius=30, 
            maxRadius=300
        )
        
        if circles is not None:
            circles = np.round(circles[0, :]).astype("int")
            # For simplicity in this demo, we take the largest circle detected
            circles = sorted(circles, key=lambda x: x[2], reverse=True)
            new_circle = circles[0] # (x, y, r)
            
            # Smoothing Logic (Exponential Moving Average or Simple Window)
            self.crater_history.append(new_circle)
            if len(self.crater_history) > 10:
                self.crater_history.pop(0)
            
            # Calculate Average
            avg_x = np.mean([c[0] for c in self.crater_history])
            avg_y = np.mean([c[1] for c in self.crater_history])
            avg_r = np.mean([c[2] for c in self.crater_history])
            self.smooth_crater = (int(avg_x), int(avg_y), int(avg_r))
            
            # For the return trigger, we still use the presence of circles
            return True
        else:
            # If no circle is detected, we slowly flush history to avoid "sticky" detections
            if self.crater_history:
                self.crater_history.pop(0)
            return False
