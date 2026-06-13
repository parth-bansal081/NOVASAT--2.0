import math
import numpy as np

class OrbitalSim:
    """Helper for basic 3D spherical rendering math."""
    MARS_RADIUS = 3389.5 # km
    
    @staticmethod
    def lat_lon_alt_to_cartesian(lat_deg, lon_deg, alt_km):
        """Converts geographic to 3D cartesian coordinates."""
        r = OrbitalSim.MARS_RADIUS + alt_km
        lat_rad = math.radians(lat_deg)
        lon_rad = math.radians(lon_deg)
        
        x = r * math.cos(lat_rad) * math.cos(lon_rad)
        y = r * math.cos(lat_rad) * math.sin(lon_rad)
        z = r * math.sin(lat_rad)
        return x, y, z

class SwarmOrbits:
    """Generative math models for Swarm AI behaviors."""
    
    @staticmethod
    def walker_delta(num_sats, time_t, altitude=500, incl_deg=55):
        """
        Mode 1: Even global coverage.
        Simplified Walker Delta (i/t/p/f): Distributes satellites evenly across orbital planes.
        Returns a list of (x, y, z) tuples.
        """
        positions = []
        planes = max(1, num_sats // 4) # Group into planes
        sats_per_plane = num_sats // planes
        
        omega_t = time_t * 0.1 # Orbital velocity simulation factor
        
        for p in range(planes):
            raan = (360.0 / planes) * p # Right Ascension of Ascending Node
            
            for s in range(sats_per_plane):
                # True Anomaly (position in orbit)
                nu = (360.0 / sats_per_plane) * s + omega_t
                
                # Phase offset (Walker f parameter simulation)
                phase_offset = (360.0 / num_sats) * p
                nu += phase_offset
                
                # Convert Keplerian-ish to Cartesian
                nu_rad = math.radians(nu)
                incl_rad = math.radians(incl_deg)
                raan_rad = math.radians(raan)
                
                # Distance from center
                r = OrbitalSim.MARS_RADIUS + altitude
                
                # Orbital plane coordinates
                x_prime = r * math.cos(nu_rad)
                y_prime = r * math.sin(nu_rad)
                z_prime = 0
                
                # Rotate by Inclination (around x-axis)
                x_inc = x_prime
                y_inc = y_prime * math.cos(incl_rad) - z_prime * math.sin(incl_rad)
                z_inc = y_prime * math.sin(incl_rad) + z_prime * math.cos(incl_rad)
                
                # Rotate by RAAN (around z-axis)
                x = x_inc * math.cos(raan_rad) - y_inc * math.sin(raan_rad)
                y = x_inc * math.sin(raan_rad) + y_inc * math.cos(raan_rad)
                z = z_inc
                
                positions.append((x, y, z))
                
        return positions

    @staticmethod
    def sun_synchronous(num_sats, time_t, altitude=300, target_lon=0):
        """
        Mode 2: Polar ring focused on a specific swath (e.g. over a storm).
        Inclination is clamped near 90-100 degrees for SSO.
        """
        positions = []
        incl_rad = math.radians(98.0) # Typical SSO inclination
        raan_rad = math.radians(target_lon + (time_t * 0.05)) # Sweeps opposite to rotation
        
        omega_t = time_t * 0.15 # Faster low-orbit velocity
        
        for s in range(num_sats):
            nu = (360.0 / num_sats) * s + omega_t
            nu_rad = math.radians(nu)
            
            r = OrbitalSim.MARS_RADIUS + altitude
            
            x_prime = r * math.cos(nu_rad)
            y_prime = r * math.sin(nu_rad)
            
            x_inc = x_prime
            y_inc = y_prime * math.cos(incl_rad)
            z_inc = y_prime * math.sin(incl_rad)
            
            x = x_inc * math.cos(raan_rad) - y_inc * math.sin(raan_rad)
            y = x_inc * math.sin(raan_rad) + y_inc * math.cos(raan_rad)
            z = z_inc
            
            positions.append((x, y, z))
            
        return positions

    @staticmethod
    def data_relay(num_sats, time_t, altitude=400, base_lat=20, base_lon=-45):
        """
        Mode 3: Pearls-on-a-string configuration aligned over a specific ground target.
        """
        positions = []
        r = OrbitalSim.MARS_RADIUS + altitude
        
        # We simulate a "string" by spreading them slightly over longitude/latitude near the target
        spread_deg = 15.0 # Total spread angle
        
        for s in range(num_sats):
            # Oscillate the string back and forth slightly over the zone
            offset = math.sin((time_t * 0.02) + (s * 0.5)) * spread_deg
            
            lat = base_lat + (offset * 0.5)
            lon = base_lon + offset
            
            x, y, z = OrbitalSim.lat_lon_alt_to_cartesian(lat, lon, altitude)
            positions.append((x, y, z))
            
        return positions
