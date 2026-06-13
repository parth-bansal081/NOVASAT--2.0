import requests
try:
    from geopy.geocoders import Nominatim
    GEOPY_AVAILABLE = True
except ImportError:
    GEOPY_AVAILABLE = False
    print("[EnvManager] Geopy not installed. Using fallback mode.")

import random
import time

class EnvironmentManager:
    """
    Handles Geolocation and Weather Intelligence.
    Uses OpenMeteo (Free, No Key) as primary weather source.
    """
    def __init__(self):
        if GEOPY_AVAILABLE:
            try:
                self.geolocator = Nominatim(user_agent="novasat_flight_exec")
            except Exception as e:
                print(f"[EnvManager] Geopy Init Error: {e}")
                self.geolocator = None
        else:
            self.geolocator = None
            
        self.current_weather = {}
    
    def get_location_name(self, lat, lon):
        """Identify launch site name from coordinates."""
        try:
            # Check known spaceports first (faster/reliable)
            known_ports = [
                ((5.2, -52.8), "Guiana Space Centre (Kourou)", 1.0), # Lat, Lon, Radius deg
                ((28.5, -80.6), "Kennedy Space Center (Cape Canaveral)", 1.0),
                ((45.9, 63.3), "Baikonur Cosmodrome", 1.0),
                ((13.7, 80.2), "Satish Dhawan Space Centre (Sriharikota)", 1.0)
            ]
            
            for (port_lat, port_lon), name, rad in known_ports:
                if abs(lat - port_lat) < rad and abs(lon - port_lon) < rad:
                    return name
            
            # Fallback to Geopy
            if self.geolocator:
                try:
                    location = self.geolocator.reverse(f"{lat}, {lon}", language='en')
                    return location.address
                except Exception as e:
                     print(f"[EnvManager] Geopy Lookup Error: {e}")
            
            return "Unknown Launch Site (Manual Coord)"
        except Exception as e:
            print(f"[EnvManager] Error: {e}")
            return "Unknown Launch Site"

    def get_weather_data(self, lat, lon):
        """
        Fetch current weather (Temperature, Wind, Humidity).
        Returns dict with status flags for Go/No-Go.
        """
        data = {
            'temp_f': 70.0,
            'wind_knots': 5.0,
            'humidity': 50.0,
            'status': 'GO',
            'details': 'Nominal'
        }
        
        try:
            # OpenMeteo API (Free, No Auth)
            url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true&hourly=temperature_2m&temperature_unit=fahrenheit&windspeed_unit=kn"
            response = requests.get(url, timeout=2)
            if response.status_code == 200:
                json_data = response.json()
                curr = json_data.get('current_weather', {})
                
                data['temp_f'] = curr.get('temperature', 70.0)
                data['wind_knots'] = curr.get('windspeed', 5.0)
                
                # Analyze forecast trend (next 6 hours)
                hourly = json_data.get('hourly', {})
                temps = hourly.get('temperature_2m', [])
                # Get next 6 hours from now (simplified, just take first 6 of forecast which starts at 00:00 or current hour? usually current)
                data['forecast_trend'] = temps[:6] if temps else []
                
        except Exception as e:
            print(f"[EnvManager] Weather API Error: {e}. Using Simulation.")
            # Simulation Fallback
            data['temp_f'] = 72.0 + random.uniform(-5, 5)
            data['wind_knots'] = 10.0 + random.uniform(-5, 15)
            data['forecast_trend'] = [data['temp_f'] + random.uniform(-1, 1) for _ in range(6)]

        # Check Constraints
        # Logic: Wind > 33 knots or Temp < 38F -> HOLD
        if data['wind_knots'] > 33.0:
            data['status'] = 'HOLD'
            data['details'] = f"WIND VIOLATION ({data['wind_knots']:.1f} kt)"
        elif data['temp_f'] < 38.0:
            data['status'] = 'HOLD'
            data['details'] = f"TEMP VIOLATION ({data['temp_f']:.1f} F)"
            
        return data

    def calculate_fuel_budget(self, delta_v_req, mass):
        """Generates Fuel Analysis Table Data."""
        # Simple Physics approximations
        drag_loss = 150.0 # m/s estimate
        gravity_loss = 1200.0 # m/s estimate
        margin = delta_v_req * 0.15
        
        total_dv = delta_v_req + drag_loss + gravity_loss + margin
        
        return {
            "min_dv": delta_v_req,
            "drag_penalty": drag_loss,
            "weather_margin": margin, # Using weather margin as general safety
            "total_dv": total_dv
        }
