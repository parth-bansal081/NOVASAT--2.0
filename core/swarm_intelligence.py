import time
import math
import cv2
import numpy as np
from core.mars_science import MarsScience

class SwarmIntelligenceNode:
    """
    Data Fusion and AI Decision Matrix for the Mars Constellation.
    Normalizes complex sensor readings into bounded [0.0 - 1.0] vectors
    and outputs a weighted determination of GLOBAL DUST STORM ALERT.
    """
    
    # Weight Matrix
    W_DUST = 0.40
    W_PRESS = 0.40
    W_MOISTURE = 0.20
    
    THREAT_THRESHOLD = 0.70

    def __init__(self):
        self.last_threat_level = 0.0
        self.active_alert = False
        self.anomaly_center = None # Tracks which node triggered the highest threat
        self.proximity_warning = False # Collision avoidance flag

    def evaluate_threat(self, raw_data_dict, storm_tracker, latest_frame=None):
        """
        Fuses data from the entire Swarm (cache of active nodes) and the 
        global StormTracker, alongside the Master Node's PiCam feed, to 
        detect the 5 Planetary Phenomena.
        """
        max_threat = 0.0
        trigger_node = None
        self.proximity_warning = False
        detected_phenomenon = None
        
        # We need the pressure drop data from the Storm Tracker
        press_drop_max = 0.0
        for nid, q in storm_tracker.history.items():
            if not q or len(q) < 2: continue
            p_start = q[0][1]
            p_end = q[-1][1]
            if p_start > 0:
                drop = (p_start - p_end) / p_start
                if drop > press_drop_max:
                    press_drop_max = drop

        # Normalize Pressure Drop: Let's assume a 5% (0.05) drop maps to 1.0 Threat.
        norm_press = min(1.0, max(0.0, press_drop_max / 0.05))

        # Core logic variables across nodes
        high_g_nodes = []
        high_temp_nodes = []
        flame_nodes = []
        high_humidity_nodes = []
        sharp_distance_drops = False

        for node_id, data in raw_data_dict.items():
            env = data.get('env', {})
            kinematics = data.get('kinematics', {})
            
            # Distance Warning
            dist = env.get('dist', 400.0)
            if 0 < dist < 10.0:
                self.proximity_warning = True
                
            # Sharp distance drop check
            if abs(dist - 50.0) < 10.0: # Simulating a sharp variation to 50cm
                sharp_distance_drops = True
                
            # Temperature
            temp = env.get('temp', 0.0)
            if temp > 45.0:
                high_temp_nodes.append(node_id)
                
            # Jitter / G-Force
            # ESP32s send accelerations
            ax = kinematics.get('ax', 0.0)
            ay = kinematics.get('ay', 0.0)
            az = kinematics.get('az', 9.8)
            g_mag = math.sqrt(ax**2 + ay**2 + az**2) / 9.8
            if g_mag > 3.0:
                high_g_nodes.append(node_id)
                
            # Analog Sensors
            flame = env.get('flame', 0)
            if flame > 50:
                flame_nodes.append(node_id)
                
            humidity = env.get('humidity', 0)
            if humidity > 65:
                high_humidity_nodes.append(node_id)
                
            # Backwards compatibility threat logic
            dust_mg = MarsScience.calculate_dust_density(dist)
            norm_dust = min(1.0, dust_mg / 100.0)
            node_threat = (norm_dust * self.W_DUST) + (norm_press * self.W_PRESS)
            data['norm_dust'] = norm_dust
            
            if node_threat > max_threat:
                max_threat = node_threat
                trigger_node = node_id

        # =========================================================
        # AI SENSOR + CAMERA FUSION - PHENOMENA DETECTION
        # =========================================================

        is_dusty = False
        has_circles = False
        is_ice_white = False

        if latest_frame is not None and isinstance(latest_frame, np.ndarray):
            # 1. Global Dust Storm Vision (Low contrast/Laplacian + Brown HSV)
            is_dusty = self._detect_dusty_cam(latest_frame)
            
            # 2. Crater / Landing Zone Vision (Hough Circles)
            has_circles = self._detect_landing_circles(latest_frame)
            
            # 3. Ice / Water Vision (White/Blue Blob Clustering)
            is_ice_white = self._detect_ice_water(latest_frame)

        # Evaluate 5 Scenarios
        if len(high_g_nodes) > 0 and len(flame_nodes) > 0:
            # 4.5 Meteor Impact (High-G + Light Spike)
            detected_phenomenon = "METEOR_IMPACT"
            trigger_node = high_g_nodes[0]
            max_threat = 1.0

        elif len(high_temp_nodes) >= 2 and len(high_g_nodes) >= 2:
            # 4.2 Solar Flare (Temp Spikes + Jitter across MULTIPLE nodes)
            detected_phenomenon = "SOLAR_FLARE"
            trigger_node = high_temp_nodes[0]
            max_threat = 1.0

        elif is_dusty and press_drop_max > 0.015:
            # 4.1 Global Dust Storm (Red Dominance + Sudden Pressure Drop)
            detected_phenomenon = "ANOMALY: DUST STORM INBOUND"
            max_threat = max(0.8, max_threat)

        elif has_circles and sharp_distance_drops:
            # 4.3 Landing Zone (Circles + Distance variation on HC-SR04)
            detected_phenomenon = "ANOMALY: GEOLOGICAL FORMATION (CRATER)"
            trigger_node = 1 
            max_threat = max(0.5, max_threat)

        elif is_ice_white and len(high_humidity_nodes) > 0:
            # 4.4 Ice / Water Deposit (White/Blue Image + High Humidity)
            detected_phenomenon = "ANOMALY: WATER ICE DETECTED"
            trigger_node = high_humidity_nodes[0]
            max_threat = max(0.4, max_threat)

        # Legacy Spike Check
        node1 = raw_data_dict.get(1, {})
        node2 = raw_data_dict.get(2, {})
        dust1 = node1.get('norm_dust', 0.0)
        dust2 = node2.get('norm_dust', 0.0)
        
        if dust1 > 0.20 and dust2 > 0.20 and detected_phenomenon is None:
            max_threat = 1.0 
            trigger_node = 1 
            detected_phenomenon = "DUST_STORM"

        self.last_threat_level = max_threat
        
        if max_threat >= self.THREAT_THRESHOLD or detected_phenomenon:
            self.active_alert = True
            self.anomaly_center = trigger_node
        else:
            self.active_alert = False
            self.anomaly_center = None
            
        return self.active_alert, max_threat, self.anomaly_center, self.proximity_warning, detected_phenomenon

    # --- OPENCV IMAGE PROCESSING HELPER FUNCTIONS ---

    def _detect_dusty_cam(self, frame):
        """Red channel dominance and contrast analysis."""
        # Split BGR
        b, g, r = cv2.split(frame)
        r_mean = np.mean(r)
        g_mean = np.mean(g)
        b_mean = np.mean(b)
        
        # Red dominance check (show red paper or filter)
        is_red_dominant = r_mean > 1.4 * g_mean and r_mean > 1.4 * b_mean
        
        # Contrast check (StdDev of grayscale)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        contrast = np.std(gray)
        
        return is_red_dominant and contrast < 60
        
    def _detect_landing_circles(self, frame):
        """HoughCircles transform for circular demo objects (coins, caps)"""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.medianBlur(gray, 7)
        
        circles = cv2.HoughCircles(
            gray, 
            cv2.HOUGH_GRADIENT, 
            dp=1.2, 
            minDist=100,
            param1=50, 
            param2=35, # Slightly lower for demo objects
            minRadius=20, 
            maxRadius=300
        )
        return circles is not None
        
    def _detect_ice_water(self, frame):
        """High brightness/low saturation for white-blue objects"""
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        s_channel = hsv[:,:,1]
        v_channel = hsv[:,:,2]
        
        # High Brightness (V > 200) and Low Saturation (S < 60)
        mask = cv2.bitwise_and(cv2.inRange(v_channel, 200, 255), cv2.inRange(s_channel, 0, 60))
        
        # Find clusters
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            if cv2.contourArea(cnt) > 800:
                return True
        return False

class HealthMonitor:
    """
    Calculates Swarm Constellation Integrity.
    """
    EXPECTED_NODES = 4
    TIMEOUT_SEC = 5.0 # Consider a node "dead" if no packets in 5 seconds

    @staticmethod
    def calculate_integrity(node_states_dict):
        """
        Calculates a percentage score of network health.
        ACTIVE = 1.0 point
        DAMAGED = 0.5 points
        MISSING = 0.0 points
        """
        score = 0.0
        
        for nid, state in node_states_dict.items():
            if state == 'ACTIVE':
                score += 1.0
            elif state == 'DAMAGED':
                score += 0.5
                
        # Integrity is percentage of alive over expected
        integrity = (score / HealthMonitor.EXPECTED_NODES) * 100.0
        return min(100.0, integrity), score

    @staticmethod
    def heal_swarm_topology(active_count):
        """
        If nodes are lost, the swarm must redistribute.
        Returns the optimal virtual swarm size and phase offsets.
        """
        if active_count >= HealthMonitor.EXPECTED_NODES:
            return 24 # Base visual swarm size
            
        # If we lost nodes, string out the virtual nodes to cover the gap
        # We drop the virtual density but maintain coverage
        virtual_size = max(4, active_count * 6)
        return virtual_size
