
class PhysicalData:
    """
    Stores Raw Hardware Telemetry (MPU6050/BMP280).
    Updated ONLY by UDP Listener (Port 8080).
    """
    def __init__(self):
        self.hw_pitch = 0.0
        self.hw_roll = 0.0
        self.hw_yaw = 0.0
        self.hw_gforce = 0.0
        self.hw_alt = 0.0
        self.last_update = 0.0

    def update(self, packet):
        """Packet: dict from UDP listener"""
        self.hw_pitch = packet.get('pitch', 0.0)
        self.hw_roll = packet.get('roll', 0.0)
        self.hw_yaw = packet.get('yaw', 0.0)
        
        acc = packet.get('accel', {})
        self.hw_gforce = math.sqrt(acc.get('x',0)**2 + acc.get('y',0)**2 + acc.get('z',0)**2) if acc else 0.0
        
        self.hw_alt = packet.get('alt', 0.0)
        self.last_update = packet.get('timestamp', 0.0)

import math

class VirtualData:
    """
    Stores AI/Physics Telemetry.
    Updated ONLY by RocketPhysicsSim.
    """
    def __init__(self):
        self.sim_pitch = 90.0
        self.sim_alt = 0.0
        self.sim_vel = 0.0
        self.sim_accel = 0.0
        self.efficiency = 100.0

    def update(self, physics_telem):
        """physics_telem: dict from RocketPhysicsSim.step()"""
        self.sim_pitch = physics_telem.get('pitch', 90.0)
        self.sim_alt = physics_telem.get('alt', 0.0)
        self.sim_vel = physics_telem.get('vel', 0.0)
        self.efficiency = physics_telem.get('efficiency', 100.0)
