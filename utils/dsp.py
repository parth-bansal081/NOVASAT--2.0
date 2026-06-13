

def calculate_rf_quality(rssi):
    """Normalizes RSSI (dBm) to 0-100% Quality metric."""
    if rssi <= -100: return 0
    if rssi >= -50: return 100
    return int(2 * (rssi + 100))

class ComplementaryFilter:
    def __init__(self, alpha=0.98):
        self.alpha = alpha
        self.angle = 0.0

    def update(self, accel_angle, gyro_rate, dt):
        # Angle = alpha * (Angle + Gyro_Rate * dt) + (1 - alpha) * Accel_Angle
        self.angle = self.alpha * (self.angle + gyro_rate * dt) + (1 - self.alpha) * accel_angle
        return self.angle

class KalmanFilter:
    def __init__(self, process_noise=1e-5, measurement_noise=1e-1, estimated_error=1.0, initial_value=0.0):
        """
        Simple 1D Kalman Filter.
        q: Process Noise Covariance (System uncertainty/jitter)
        r: Measurement Noise Covariance (Sensor noise)
        p: Estimation Error Covariance
        x: Value estimate
        """
        self.q = process_noise
        self.r = measurement_noise
        self.p = estimated_error
        self.x = initial_value
        self.k = 0.0 # Kalman Gain

    def update(self, measurement):
        # 1. Prediction Update
        # self.p = self.p + self.q
        # self.x = self.x (No control input model)
        self.p = self.p + self.q

        # 2. Measurement Update
        self.k = self.p / (self.p + self.r)
        self.x = self.x + self.k * (measurement - self.x)
        self.p = (1 - self.k) * self.p
        
        return self.x
