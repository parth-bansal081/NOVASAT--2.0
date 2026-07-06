# 🛰️ NOVASAT: Autonomous Swarm Cyber-Physical Sandbox

⚡ **A Secure AI-Driven HIL Simulation Platform for Next-Gen Space Constellations**

[![Security: Zero-Trust](https://img.shields.io/badge/Security-Zero--Trust-red.svg)](#-zero-trust-architecture)
[![Core: Python / PyQt6 / C++](https://img.shields.io/badge/Stack-PyQt6%20%7C%20C%2B%2B%20%7C%20Embedded-blue.svg)](#-technical-architecture)
[![HIL: Hardware-in-the-Loop](https://img.shields.io/badge/Hardware-HIL%20Validated-orange.svg)](#-hardware-in-the-loop-hil-testbed)
[![Licence: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 🔴 The Scaled Problem
As LEO satellite constellations expand exponentially under global space agencies (NASA, ESA) and mega-commercial operators (Starlink), manual swarm management is obsolete. Modern configurations rely deeply on autonomous inter-satellite networks. This structural shift introduces critical single-point vulnerabilities: a security breach or spatial compromise on a single edge-node can trigger a cascading network failure across the entire swarm—reminiscent of the real-world **Viasat KA-SAT cyberattack**.

## 🟢 The Solution Overview
**NOVASAT** is an enterprise-grade testing, fuzzing, and simulation environment designed to stress-test distributed swarm architectures against zero-day cyber-physical anomalies before orbital injection. By coupling a high-performance **PyQt6 Digital Twin Ground Station** with **Hardware-in-the-Loop (HIL) node arrays**, NOVASAT provides continuous validation against edge-spoofing, telemetry manipulation, and coordination faults.

---

## ✨ Key Capabilities

* **🤖 AI-Driven Predictive Anomaly Monitoring** — Moving beyond passive threshold checks to identify malicious data drift and isolate bad actors before cluster infection.
* **🔒 Hardware-Accelerated Zero-Trust Mesh** — Every inter-satellite message requires cryptographic validation executing at the bare-metal layer.
* **📐 Autonomous Swarm Reconfiguration** — Real-time FDIR (Fault Detection, Isolation, and Recovery) path-finding logic re-interpolates cluster geometry instantly if a node drops out.
* **🔑 Air-Gapped Two-Layer MFA** — Total ground-station control immunity utilizing physical hardware-key validation coupled with rolling offline TOTP algorithms.
* **🖥️ Multi-Modal Mission Command Dashboard** — Live multi-mode toggle interface visualizing 3D spatial orientation data pulled directly from the hardware network matrix.

---

## 📐 Technical Architecture

NOVASAT separates its components cleanly between low-latency edge nodes and an asynchronous, thread-safe command hub:

+----------------------------+             +----------+----------+
|  Edge Swarm Cluster Arrays |             |  PyQt6 Ground Control  |
|  [ESP32/ESP12E Bare-Metal] |             |  - QThread Ingestion  |
|  - HMAC-SHA256 Handshake   | <=========> |  - OpenCV Visual AI   |
|  - MPU6050 Spatial Vector  |    UDP      |  - 3D Digital Twin    |
|  - Localized FDIR Core     |  Port 4210  |  - FDIR Trigger Suite |
+----------------------------+             +-----------------------+

### High-Fidelity Data Pipeline
1. **Telemetry Capture:** Physical edge nodes process multi-axis inertial tracking data locally.
2. **Cryptographic Signing:** Telemetry frames are packed alongside an encrypted cryptographic signature code directly on-chip.
3. **Ingestion Layer:** The Ground Station handles concurrent high-frequency UDP frames via isolated `QThread` ingestion sockets, protecting the main UI execution line from thread starvation or dropped packets.

---

## 🛠️ Hardware-in-the-Loop (HIL) Testbed

To maintain extreme financial feasibility while mirroring precise space-system deployments, the platform implements a low-overhead physical infrastructure model:

| Micro-Architecture Component | Operational Flight Assignment |
| :--- | :--- |
| **Orchestration Master Node** | Swarm synchronization controller simulation |
| **ESP Network Array Components** | Cryptographic edge satellites |
| **MPU6050 IMU Accelerometers** | Real-time spatial drift and trajectory telemetry mapping |
| **Physical Security Token Deck** | Master command authorization terminal barrier |

---

## 🚀 Getting Started

### Prerequisites

* Python 3.10+
* C++17 Toolchain (for optimized edge firmware compilation)
* Qt6 Libraries

### 1. Repository Installation
```bash
git clone [https://github.com/yourusername/novasat-sandbox.git](https://github.com/yourusername/novasat-sandbox.git)
cd novasat-sandbox
2. Environment Configurations
Bash
python -m venv venv
source venv/bin/activate  # On Windows use `venv\Scripts\activate`
pip install -r requirements.txt
3. Launching the Simulator
Bash
python main.py --interface=mission-control --secure-boot=true
👥 The Development Team: "The Hawks"
Parth Bansal – Senior Developer & AI Engineer (Flight Software Architecture, Microcontroller Logic, System Core)

Srishti Thakur – Research Analyst & Hardware Engineer (Systems Framework Strategy, Frontend Orchestration, HIL Testbed)
