import math
import time
from collections import deque

class MarsScience:
    """
    Dedicated logic module for interpreting COTS sensors in a simulated Martian Environment.
    Constants:
        g = 3.72 m/s^2 (Martian Gravity)
        M_co2 = 0.04401 kg/mol (Molar mass of Martian Atmosphere)
        R_star = 8.31446 J/(mol·K) (Universal Gas Constant)
    """
    G_MARS = 3.72
    M_CO2 = 0.04401
    R_STAR = 8.31446

    @staticmethod
    def calculate_dust_density(ultrasonic_distance):
        """
        Interprets HC-SR04 ultrasonic 'scatter' (or raw distance if no return) 
        as an airborne dust density proxy for Mars.
        Returns mg/m^3.
        """
        # A simple proxy: Shorter distance or noise = denser scatter.
        # Assuming nominal clear air gives max range (~400cm).
        # We invert this so lower distance = higher dust.
        if ultrasonic_distance <= 0 or ultrasonic_distance > 400:
            return 0.0 # Clear or out of range
        
        # Max dust at 5cm, Min dust at 400cm
        density = 100.0 * (1.0 - (ultrasonic_distance / 400.0))
        return max(0.0, density)

    @staticmethod
    def calculate_water_vapor(hw201_analog_val):
        """
        Maps HW-201 soil moisture sensor analog inverted values (0-4095) 
        to an 'Atmospheric Water Vapor' percentage (0-100%).
        """
        # HW-201 is typically inverted: 4095 is dry, 0 is submerged.
        # We'll map this linearly to a 0-100% moisture reading.
        # Ensure we clamp it.
        val = max(0, min(4095, hw201_analog_val))
        vapor_pct = 100.0 * (1.0 - (val / 4095.0))
        return vapor_pct
        
    @classmethod
    def mars_hypsometric_altimeter(cls, p, p0, temp_c):
        """
        Calculates altitude above the Martian datum using the Hypsometric equation.
        h = (R* * T_avg) / (g * M) * ln(P0 / P)
        """
        if p <= 0 or p0 <= 0:
            return 0.0
            
        temp_k = temp_c + 273.15
        
        # Height = (R* * T) / (g * M) * ln(P0 / P)
        scale_height_factor = (cls.R_STAR * temp_k) / (cls.G_MARS * cls.M_CO2)
        altitude = scale_height_factor * math.log(p0 / p)
        
        return altitude


class StormTracker:
    """
    Aggregates pressure readings from all active swarm nodes to detect global dust storms.
    """
    def __init__(self, window_seconds=10.0, drop_threshold_pct=5.0):
        self.window = window_seconds
        self.drop_threshold = drop_threshold_pct / 100.0
        
        # Structure: {node_id: deque([(time, pressure), ...])}
        self.history = {}

    def push_reading(self, node_id, pressure):
        """Adds a new pressure reading for a node, cleaning up old ones."""
        now = time.time()
        
        if node_id not in self.history:
            self.history[node_id] = deque()
            
        q = self.history[node_id]
        q.append((now, pressure))
        
        # Prune older than window
        while q and (now - q[0][0]) > self.window:
            q.popleft()

    def check_storm_status(self):
        """
        Evaluates the 10-second history for all nodes.
        Returns True if >= 3 nodes experience a >5% pressure drop.
        """
        nodes_in_storm = 0
        
        for node_id, q in self.history.items():
            if not q: continue
            
            # Get earliest and latest pressure in the buffer
            p_start = q[0][1]
            p_end = q[-1][1]
            
            if p_start <= 0: continue
            
            drop_pct = (p_start - p_end) / p_start
            if drop_pct > self.drop_threshold:
                nodes_in_storm += 1
                
        return nodes_in_storm >= 3
