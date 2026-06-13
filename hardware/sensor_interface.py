from abc import ABC, abstractmethod

class SensorInterface(ABC):
    """
    Abstract Base Class for Sensor implementations.
    Defines the contract for reading telemetry data.
    """
    
    @abstractmethod
    def initialize(self):
        """Setup sensor connection (I2C, SPI, etc)."""
        pass

    @abstractmethod
    def read_data(self) -> dict:
        """
        Returns a dictionary containing sensor data.
        Expected format:
        {
            'accel': {'x': float, 'y': float, 'z': float},
            'gyro': {'x': float, 'y': float, 'z': float}
        }
        """
        pass
        
    @abstractmethod
    def cleanup(self):
        """Release resources."""
        pass
