import threading
import time
from collections import deque

class SignalLatencyManager:
    """
    Simulates Deep Space (Earth-Mars) Delay Tolerant Networking (DTN).
    Queues incoming UDP packets and yields them only after 'delay_seconds'
    has elapsed since their arrival.
    """
    def __init__(self, delay_seconds=5.0):
        self.delay_seconds = delay_seconds
        self.enabled = False
        self.queue = deque()
        self.lock = threading.Lock()
        
    def toggle_latency(self, state):
        with self.lock:
            self.enabled = state
            if not self.enabled:
                # Flush the queue if we turn it off
                self.queue.clear()
        
    def push_packet(self, packet):
        """Called by the UDP listener thread when a packet arrives."""
        if not self.enabled:
            return packet # Pass-through immediately
            
        with self.lock:
            arrival_time = time.time()
            self.queue.append((arrival_time, packet))
            
        return None # Return None meaning it was queued
        
    def poll_packets(self):
        """
        Called periodically (e.g. by a QTimer) in the main thread.
        Returns a list of packets that have matured past the delay.
        """
        if not self.enabled:
            return []
            
        ready_packets = []
        now = time.time()
        
        with self.lock:
            while self.queue:
                arrival_time, packet = self.queue[0]
                if now - arrival_time >= self.delay_seconds:
                    ready_packets.append(packet)
                    self.queue.popleft()
                else:
                    # Queue is strictly chronologically ordered
                    break 
                    
        return ready_packets
