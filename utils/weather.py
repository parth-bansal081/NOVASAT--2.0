import json
import urllib.request
import urllib.error

class WeatherService:
    """
    Fetches real-time weather data from Open-Meteo API.
    Zero-dependency implementation using standard library.
    """
    
    BASE_URL = "https://api.open-meteo.com/v1/forecast"

    @staticmethod
    def fetch_weather(lat, lon):
        """
        Fetches current weather for the given coordinate.
        Returns dict: {
            'temp': float (C),
            'pressure': float (hPa), 
            'wind_speed': float (m/s),
            'wind_dir': float (deg),
            'is_estimated': bool
        }
        """
        try:
            # Construct URL
            # Open-Meteo Free API: hourly=pressure_msl & current_weather=true
            url = f"{WeatherService.BASE_URL}?latitude={lat}&longitude={lon}&current_weather=true&hourly=pressure_msl"
            
            # Request with timeout
            with urllib.request.urlopen(url, timeout=3.0) as response:
                if response.status == 200:
                    data = json.loads(response.read().decode())
                    current = data.get('current_weather', {})
                    hourly = data.get('hourly', {})
                    
                    # Extract Pressure (Find index closest to now)
                    # Open-Meteo returns ISO8601 times. We can just take the first element (now) 
                    # or match user time. For simplicity, we take the 0-th index if "current" is close 
                    # but hourly starts at 00:00 often. 
                    # Actually, 'current_weather' has 'time'. We can match that.
                    # Simplified: Just grab the first element of hourly? No, likely 00:00 today.
                    # Best effort: Use index based on current hour (0-23).
                    # Actually, let's just use 1013 if complex, but User wants FIX.
                    # Let's try to get matching index.
                    pressure = 1013.25
                    try:
                        import datetime
                        now_str = current.get('time') # "2023-10-27T10:00"
                        # Find this string in hourly['time']
                        if now_str and 'time' in hourly and 'pressure_msl' in hourly:
                             if now_str in hourly['time']:
                                 idx = hourly['time'].index(now_str)
                                 pressure = hourly['pressure_msl'][idx]
                    except:
                        pass

                    # Extract Data
                    return {
                        'temp': current.get('temperature', 25.0),
                        'pressure': pressure, 
                        'wind_speed': current.get('windspeed', 0.0) / 3.6, # km/h -> m/s
                        'wind_dir': current.get('winddirection', 0.0),
                        'is_estimated': False
                    }
                    
        except Exception as e:
            print(f"[WeatherService] API Failed: {e}")
            pass
            
        # Fallback / Estimated Data
        return {
            'temp': 25.0,
            'pressure': 1013.25,
            'wind_speed': 2.0,
            'wind_dir': 45.0,
            'is_estimated': True
        }

    @staticmethod
    def get_density(pressure_hpa, temp_c):
        """Calculates Air Density (kg/m^3) from Ideal Gas Law."""
        # rho = p / (R_specific * T)
        # p in Pascals (hPa * 100)
        # R = 287.058 J/(kg·K) for dry air
        # T in Kelvin (C + 273.15)
        
        p_pa = pressure_hpa * 100.0
        r_specific = 287.058
        t_kelvin = temp_c + 273.15
        
        return p_pa / (r_specific * t_kelvin)
