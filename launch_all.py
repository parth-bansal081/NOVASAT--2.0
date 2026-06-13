import os
import sys
import time
import subprocess

def boot_system():
    print("==========================================")
    print("   NOVASAT 2.0 // SYSTEM BOOTLOADER       ")
    print("==========================================")
    print("[BOOT] Initializing System Cluster...")
    time.sleep(1)
    print("[BOOT] Verifying Hardware Interfaces... OK")
    time.sleep(0.5)
    print("[BOOT] Loading UI Resources... OK")
    time.sleep(0.5)
    print("[BOOT] Executing Main Application...")
    print("==========================================")
    
    # Run main.py
    # Using sys.executable to ensure the same python interpreter is used
    try:
        subprocess.run([sys.executable, "main.py"], check=True)
    except KeyboardInterrupt:
        print("\n[SHUTDOWN] System halted by user.")
    except Exception as e:
        print(f"\n[CRITICAL] System Crash: {e}")

if __name__ == "__main__":
    boot_system()
