import threading
import time

MOCK_MODE = False

class HardwareManager:
    """
    Facade for Constellation Hardware interactions.
    Simplified for Mars Constellation Swarm Architecture.
    """
    def __init__(self):
        self.running = True
        self.callbacks = []
        
    def register_callback(self, callback):
        self.callbacks.append(callback)
        
    def inject_telemetry(self, data):
        """Pass external telemetry (UDP) to all registered callbacks."""
        for cb in self.callbacks:
            cb(data)

    def stop(self):
        self.running = False
