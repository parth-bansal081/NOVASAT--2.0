import os
import pandas as pd
import numpy as np

def generate_base_mgs_telemetry(num_records=1000):
    """
    Synthesize a base trajectory string representing a single NASA MGS pass
    over the Martian surface.
    """
    t = np.arange(num_records)
    
    # 1. Trajectory (Orbit)
    # Latitude swings pole-to-pole
    lat = 90.0 * np.sin(t * 0.05) 
    lon = (t * 0.2) % 360 - 180
    alt = 400.0 + 10.0 * np.cos(t * 0.01) # 400km +/- 10km
    
    # 2. Environmental Readings
    # Pressure roughly correlates to altitude and latitude (lower at poles due to CO2 freezing)
    base_press = 6.1 # hPa Martian datum
    press = base_press - (abs(lat) / 90.0) * 1.5 + np.random.normal(0, 0.05, num_records)
    
    # Temperature (Colder at poles, warmer at equator)
    temp = -60.0 + (90.0 - abs(lat)) * 0.8 + np.sin(t * 0.1) * 10.0 + np.random.normal(0, 2.0, num_records)
    
    # Dust Opacity (Spikes occasionally representing storms)
    dust = np.abs(np.sin(t * 0.02) * np.sin(t * 0.07)) * 1.5 + np.random.normal(0.1, 0.05, num_records)
    # Inject a distinct, large storm in the middle of the dataset
    storm_start, storm_end = int(num_records * 0.4), int(num_records * 0.6)
    dust[storm_start:storm_end] += 3.0 + np.random.normal(0, 0.5, storm_end - storm_start)
    press[storm_start:storm_end] -= 0.8 # Pressure drop corresponding to storm
    
    df = pd.DataFrame({
        'Time_Step': t,
        'Latitude': lat,
        'Longitude': lon,
        'Altitude_km': alt,
        'Thermal_Temp_C': temp,
        'Atmospheric_Pressure_hPa': press,
        'Dust_Opacity_Tau': dust
    })
    
    return df

def shape_swarm_nodes(base_df):
    """
    Splits the single trajectory into 3 simultaneous node streams:
    Alpha (Lead), Beta (Follower: lag 50 ticks), Gamma (Parallel: Lat + 2.0)
    """
    # 1. Satellite Alpha (Lead)
    # Alpha gets the trajectory exactly as-is.
    df_alpha = base_df.copy()
    
    # 2. Satellite Beta (Follower)
    # Beta experiences what Alpha saw 50 timesteps ago.
    # We shift the dataframe down by 50.
    df_beta = base_df.shift(50)
    
    # 3. Satellite Gamma (Parallel)
    # Gamma is at the same point in time, but 2 degrees Latitude off.
    # We assume the environment is identical for simplicity, but coordinates differ.
    df_gamma = base_df.copy()
    df_gamma['Latitude'] += 2.0
    
    return df_alpha, df_beta, df_gamma

def map_hardware_sensors(df, prefix):
    """
    Transforms the scientific terminology into our hardware array nomenclature.
    Returns a dataframe with renamed columns prefixed by the Node name.
    """
    # Rename columns to hardware equivalents
    mapping = {
        'Thermal_Temp_C': 'BME280_Temp',
        'Atmospheric_Pressure_hPa': 'BME280_Pressure',
        'Dust_Opacity_Tau': 'HCSR04_Reflectivity',
        'Latitude': 'Lat',
        'Longitude': 'Lon',
        'Altitude_km': 'Alt'
    }
    
    mapped_df = df.rename(columns=mapping).copy()
    
    # Prefix all columns except Time_Step
    rename_dict = {col: f"{prefix}_{col}" for col in mapped_df.columns if col != 'Time_Step'}
    mapped_df = mapped_df.rename(columns=rename_dict)
    
    return mapped_df

def merge_swarm_dataset():
    """Main pipeline execution."""
    print("Synthesizing Base MGS TES Dataset...")
    base_df = generate_base_mgs_telemetry(num_records=1000)
    
    print("Applying Orbital Mechanics offsets...")
    df_a, df_b, df_c = shape_swarm_nodes(base_df)
    
    print("Mapping to Hardware Sensors...")
    df_a = map_hardware_sensors(df_a, "ALPHA")
    df_b = map_hardware_sensors(df_b, "BETA")
    df_c = map_hardware_sensors(df_c, "GAMMA")
    
    # Merge on Time_Step
    print("Merging Telemetry Arrays...")
    merged = pd.merge(df_a, df_b, on='Time_Step', how='left')
    merged = pd.merge(merged, df_c, on='Time_Step', how='left')
    
    # Fill NaN values for the first 50 ticks of Beta with 0 or drop them
    # Given telemetry needs clean reads, we'll backfill or replace with nominal
    merged = merged.fillna(method='bfill') 
    
    # Ensure export directory exists
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'historical')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'merged_swarm_telemetry.csv')
    
    merged.to_csv(out_path, index=False)
    print(f"Dataset successfully exported to: {out_path}")
    print(f"Final Shape: {merged.shape}")
    print("Sample Output:")
    print(merged.head())

if __name__ == "__main__":
    merge_swarm_dataset()
