class SensorFusionAI:
    def __init__(self, node_id="0"):
        self.node_id = node_id
        
    def process(self, frame, telemetry_env, telemetry_kinematics):
        """
        Lite Version: Skips all OpenCV processing.
        Returns None to indicate no specific phenomenon detected.
        """
        return None
