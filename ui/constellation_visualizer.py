import math
import numpy as np
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel
from PyQt6.QtCore import QTimer, Qt
import pyqtgraph as pg
import pyqtgraph.opengl as gl

# Colors (matching the command center theme)
BG_COLOR = "#0B0C10"
CYAN = "#66FCF1"
DARK_CYAN = "#45A29E"
GREY = "#C5C6C7"
GREEN = "#00FF41"
RED = "#FF003C"
MAGENTA = "#FF00FF"
ORANGE = "#FFA500"

class ConstellationVisualizer(QWidget):
    """
    3D Interactive OpenGL Visualizer for the NOVASAT Swarm.
    Renders nodes as distinct 3D objects, draws coverage cones, and calculates real-time angular arcs.
    """
    def __init__(self, is_ai=False):
        super().__init__()
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        
        # Is this the AI Target map, or the Actual Hardware map?
        self.is_ai = is_ai 
        
        # Title removed to save space (handled by parent FutureisticPanel)
        
        # 3D OpenGL View
        self.view = gl.GLViewWidget()
        self.view.opts['distance'] = 25 # Set initial zoom level
        self.view.opts['elevation'] = 30 # Tilt down slightly
        self.view.opts['azimuth'] = 45 # Rotate slightly
        self.view.setBackgroundColor((11, 12, 16, 255)) # Match BG_COLOR hex exactly
        self.layout.addWidget(self.view)
        
        # Add a coordinate grid / "Planet Surface" reference floor
        self.grid = gl.GLGridItem()
        self.grid.setSize(x=20, y=20)
        self.grid.setSpacing(x=2, y=2)
        self.grid.translate(0, 0, -5) # Lower it below the swarm slightly
        self.view.addItem(self.grid)

        # Draw a central "Planet Anchor" Reference Point
        md = gl.MeshData.sphere(rows=10, cols=20, radius=2.0)
        self.planet_core = gl.GLMeshItem(meshdata=md, smooth=True, color=(30/255, 30/255, 40/255, 0.4), shader='shaded')
        self.planet_core.translate(0, 0, -8)
        self.view.addItem(self.planet_core)

        # 3D Node Rendering Collections (Persistent Scatter Arrays)
        self.node_scatter = gl.GLScatterPlotItem(pos=np.empty((0,3)), size=15.0, color=(1.0, 1.0, 1.0, 1.0), pxMode=True)
        self.view.addItem(self.node_scatter)
        
        self.cone_meshes = {} # nid -> GLMeshItem
        
        # Single line item for all arcs
        self.arc_item = gl.GLLinePlotItem(pos=np.empty((0,3)), mode='lines', color=(0.0, 1.0, 1.0, 0.8), width=2.0)
        self.view.addItem(self.arc_item)
        
        # State Data
        self.actual_positionsCache = {} # 3D tuples (x,y,z)
        self.chain_history = [] 
        self.sim_time = 0.0
        
        # Core Parameters
        self.mode = "WALKER_DELTA"
        self.anomaly_node = None
        self.active_threat = None 
        self.node_states = {} # nid -> ACTIVE, DAMAGED, MISSING
        
        # Sliding Animation State
        self.current_render_pts = {} # nid -> np.array([x, y, z])
        self.lerp_speed = 0.08 # Smoothness of the slide
        
        self.init_node_mapping()
        
        # Update Loop
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_scene)
        self.timer.start(50)  # 20fps for rendering stability
        
        self.ai_pts = [] # Holds the intended coordinates for drawing links
        self._last_drawn_arcs = {} # Prevent over-labeling

    def init_node_mapping(self):
        # Master Node (1) permanently anchored at 3D center (0, 0, 0)
        # We moved the center from the 2D (5,5) to true 3D Origin for better rotation math
        self.node_mapping = {
            1: (0, 0, 0),
            2: (-2, 2, 0),
            3: (2, 2, 0),
            4: (0, -2, 0)
        }

    def set_mode(self, mode_str):
        self.mode = mode_str
        
    def set_anomaly(self, node_id):
        self.anomaly_node = node_id
        
    def clear_evasion(self):
        self.active_threat = None
        
    def set_node_states(self, states_dict):
        self.node_states = states_dict
        
    def update_chain_history(self, leader_pos):
        self.chain_history.append(leader_pos)
        if len(self.chain_history) > 40:
            self.chain_history.pop(0)

    # -----------------------------------------------------
    # MATH: GENERATING 3D COORDS FOR THE 8 MODES
    # -----------------------------------------------------
    def generate_ai_formation(self, pattern_type):
        """Self-healing math based on active node count in 3D Cartesian space."""
        positions = []
        
        # Evaluate alive network
        alive_nodes = [nid for nid, state in self.node_states.items() if state in ['ACTIVE', 'DAMAGED']]
        num_active = len(alive_nodes)
        
        if num_active == 0:
            return []
            
        if self.mode == "MANUAL_OVERRIDE":
            return self.get_actual_positions(alive_nodes)
            
        elif self.mode == "STORM_CHASER":
            center_x, center_y, center_z = 0, 0, 0
            if self.anomaly_node is not None and self.anomaly_node in self.node_mapping:
                center_x, center_y, center_z = self.node_mapping[self.anomaly_node]
            
            radius = 2.5
            for i in range(num_active):
                angle = (i * 2 * math.pi) / num_active
                nx = center_x + radius * math.cos(angle)
                ny = center_y + radius * math.sin(angle)
                nz = center_z + (math.sin(self.sim_time + angle)) # Add bob-wave
                positions.append((nx, ny, nz))
            return positions
            
        elif self.mode == "COMMUNICATION_SWARM":
            # Star Pattern (3.0 Radius)
            center_x, center_y, center_z = 0.0, 0.0, 0.0
            for nid in alive_nodes:
                 if nid == 1: positions.append((center_x, center_y, center_z))
            workers = [n for n in alive_nodes if n != 1]
            num_workers = len(workers)
            if num_workers > 0:
                radius = 3.0
                orbital_speed = 0.5 
                time_offset = (self.sim_time * orbital_speed)
                angle_step = (2 * math.pi) / num_workers
                for i in range(num_workers):
                    ang = (i * angle_step) + time_offset
                    wx = center_x + radius * math.cos(ang)
                    wy = center_y + radius * math.sin(ang)
                    positions.append((wx, wy, 0.0))
            return positions

        elif self.mode == "SURVEILLANCE_SWARM":
            # Wide Circular 360 Ring
            center_x, center_y, center_z = 0.0, 0.0, 0.0
            for nid in alive_nodes:
                 if nid == 1: positions.append((center_x, center_y, center_z))
            workers = [n for n in alive_nodes if n != 1]
            num_workers = len(workers)
            if num_workers > 0:
                radius = 6.0
                orbital_speed = 0.3 
                time_offset = (self.sim_time * orbital_speed)
                angle_step = (2 * math.pi) / num_workers
                for i in range(num_workers):
                    ang = (i * angle_step) + time_offset
                    wx = center_x + radius * math.cos(ang)
                    wy = center_y + radius * math.sin(ang)
                    positions.append((wx, wy, 0.0))
            return positions

        elif self.mode == "MAPPING_SWARM":
            # Static Grid (Locked into 2D plane offset relative to master)
            center_x, center_y, center_z = 0.0, 0.0, 0.0
            for nid in alive_nodes:
                 if nid == 1: positions.append((center_x, center_y, center_z))
            workers = [n for n in alive_nodes if n != 1]
            offsets = [(-3.0, -3.0), (3.0, -3.0), (-3.0, 3.0)]
            for i in range(len(workers)):
                idx = i % len(offsets)
                positions.append((center_x + offsets[idx][0], center_y + offsets[idx][1], 0.0))
            return positions
            
        elif self.mode == "NAVIGATION_SWARM":
            # 120-Degree Fixed Triangle
            center_x, center_y, center_z = 0.0, 0.0, 0.0
            for nid in alive_nodes:
                 if nid == 1: positions.append((center_x, center_y, center_z))
            workers = [n for n in alive_nodes if n != 1]
            num_workers = len(workers)
            if num_workers > 0:
                radius = 5.0
                orbital_speed = 0.1 
                time_offset = (self.sim_time * orbital_speed)
                angle_step = math.radians(120.0) # Fixed 120!
                for i in range(num_workers):
                    ang = (i * angle_step) + time_offset
                    wx = center_x + radius * math.cos(ang)
                    wy = center_y + radius * math.sin(ang)
                    positions.append((wx, wy, 0.0))
            return positions
            
        elif self.mode == "EMERGENCY_RECOVERY_SWARM":
            # Historical 3D Snake
            if not self.chain_history:
                center_x, center_y, center_z = 0.0, 0.0, 0.0
                return [(center_x, center_y, center_z) for _ in range(num_active)]
                
            for i in range(num_active):
                idx = -1 - (i * 10)
                if idx < -len(self.chain_history): idx = 0
                positions.append(self.chain_history[idx])
            return positions
            
        elif self.mode == "RESEARCH_SWARM":
            # 30-40 deg Narrow Cluster
            center_x, center_y, center_z = 0.0, 0.0, 0.0 
            for nid in alive_nodes:
                 if nid == 1: positions.append((center_x, center_y, center_z))
            workers = [n for n in alive_nodes if n != 1]
            num_workers = len(workers)
            if num_workers > 0:
                radius = 1.5 
                orbital_speed = 0.2
                time_offset = (self.sim_time * orbital_speed)
                spread_rad = math.radians(40)
                angle_step = spread_rad / max(1, num_workers)
                for i in range(num_workers):
                    ang = (i * angle_step) + time_offset
                    wx = center_x + radius * math.cos(ang)
                    wy = center_y + radius * math.sin(ang)
                    positions.append((wx, wy, math.sin(ang*2))) # Slight Z wobble for visual density
            return positions

        elif self.mode == "POWER_MANAGEMENT_SWARM":
            # Parallel Alignment for Solar vectors
            center_x, center_y, center_z = 0.0, 0.0, 0.0 
            for nid in alive_nodes:
                 if nid == 1: positions.append((center_x, center_y, center_z))
            workers = [n for n in alive_nodes if n != 1]
            num_workers = len(workers)
            if num_workers > 0:
                spacing = 2.5
                for i in range(num_workers):
                    wx = center_x + (spacing * (i + 1))
                    wy = center_y
                    positions.append((wx, wy, 0.0))
            return positions

        elif self.mode == "AI_CONTROL_SWARM":
            # Staggered 3D Mesh Ring
            center_x, center_y, center_z = 0.0, 0.0, 0.0
            for nid in alive_nodes:
                 if nid == 1: positions.append((center_x, center_y, center_z))
            workers = [n for n in alive_nodes if n != 1]
            num_workers = len(workers)
            if num_workers > 0:
                orbital_speed = 0.4
                time_offset = (self.sim_time * orbital_speed)
                angle_step = math.radians(90.0) 
                for i in range(num_workers):
                    radius = 3.0 if i % 2 == 0 else 6.0
                    ang = (i * angle_step) + time_offset
                    wx = center_x + radius * math.cos(ang)
                    wy = center_y + radius * math.sin(ang)
                    # Height variation for 3D routing visibility
                    hz = 2.0 if i % 2 == 0 else -2.0 
                    positions.append((wx, wy, hz))
            return positions

        # Default Fallback (Walker Delta Base)
        has_master = 1 in alive_nodes
        center_x, center_y, center_z = 0.0, 0.0, 0.0
        for nid in alive_nodes:
             if nid == 1: positions.append((center_x, center_y, center_z))
             
        workers = [n for n in alive_nodes if n != 1]
        num_workers = len(workers)
        if num_workers > 0:
            radius = 4.0
            orbital_speed = 0.5
            time_offset = (self.sim_time * orbital_speed)
            angle_step = (2 * math.pi) / num_workers
            for i in range(num_workers):
                ang = (i * angle_step) + time_offset
                wx = center_x + radius * math.cos(ang)
                wy = center_y + radius * math.sin(ang)
                positions.append((wx, wy, math.sin(ang)*1.5)) # Slight 3D inclination
        return positions

    # -----------------------------------------------------
    # SYSTEM INTERFACES
    # -----------------------------------------------------
    def get_actual_positions(self, active_nodes):
        """Returns physical coordinates computed from Hardware Double-Integration."""
        pts = []
        for n in active_nodes:
            if n in self.actual_positionsCache:
                pts.append(self.actual_positionsCache[n])
            else:
                pts.append(self.node_mapping.get(n, (0.0, 0.0, 0.0)))
        return pts

    def update_actual_nodes(self, kinematic_states):
        """Translates 2D Kinematics engine data into UI 3D Map frame coordinates."""
        # Note: In a true system, ESP32 sends Z-accel which Double Integrates to Z-position.
        # But for this dashboard, we map kinematics.x -> OpenGL X, and kinematics.y -> OpenGL Y.
        # We hold Z at 0 currently for standard node drifts.
        for nid, state in kinematic_states.items():
            # Apply scaling factor to convert physics units to UI view units
            ui_x = state.x * 0.5 
            ui_y = state.y * 0.5 
            self.actual_positionsCache[nid] = (ui_x, ui_y, 0.0)

    def draw_link_lines(self, actual_pts, ai_pts):
        """Stores AI mapping targets for the next frame render."""
        self.ai_pts = ai_pts

    # -----------------------------------------------------
    # MAIN 3D RENDER LOOP
    # -----------------------------------------------------
        pass
        
    def _create_cube(self, x, y, z, color_rgba, size=1.5):
        # Deprecated: Using Scatterplot array directly for all nodes to prevent OpenGL crashes
        pass
        
    def _create_coverage_cone(self, x, y, z, color_rgba):
        # Cylinder dropping down towards the planet surface
        md = gl.MeshData.cylinder(rows=10, cols=20, radius=[1.5, 0.1], length=8.0)
        # By default cylinder extends up Z. We scale it negatively or rotate it to face DOWN
        mesh = gl.GLMeshItem(meshdata=md, smooth=True, color=color_rgba, shader='shaded')
        # Translate it so top matches node, and rotate to point toward planet core (roughly down Z)
        mesh.translate(x, y, z)
        mesh.rotate(180, 1, 0, 0)
        return mesh

    def update_scene(self):
        """Fires 20x a second to redraw all OpenGL elements using persistent matrices."""
        self.sim_time += 0.05
        
        alive_nodes = [nid for nid, state in self.node_states.items() if state in ['ACTIVE', 'DAMAGED']]
        
        # 1. Update Path History
        if not self.is_ai and len(alive_nodes) > 0:
            leader = alive_nodes[0]
            if 1 in alive_nodes: leader = 1
            if leader in self.actual_positionsCache:
                self.update_chain_history(self.actual_positionsCache[leader])
            elif leader in self.node_mapping:
                self.update_chain_history(self.node_mapping[leader])

        # 2. Determine target coordinates to render
        target_points = {} # nid -> (x, y, z)
        
        if self.is_ai:
            ai_targets = self.generate_ai_formation(self.mode)
            for i, nid in enumerate(alive_nodes):
                if i < len(ai_targets):
                    target_points[nid] = ai_targets[i]
        else:
            all_known = set(self.node_states.keys())
            all_known.update(self.actual_positionsCache.keys())
            all_known.update(self.node_mapping.keys())
            for n in all_known:
                state = self.node_states.get(n, 'MISSING')
                if state in ['ACTIVE', 'DAMAGED']:
                    if n in self.actual_positionsCache:
                        target_points[n] = self.actual_positionsCache[n]
                    else:
                        target_points[n] = self.node_mapping.get(n, (0.0, 0.0, 0.0))
                else: 
                    # Missing -> Render at last known spot
                    if n in self.actual_positionsCache:
                        target_points[n] = self.actual_positionsCache[n]
                    elif n in self.node_mapping:
                        target_points[n] = self.node_mapping.get(n)

        # 2.5 Apply Sliding Animation (LERP)
        for nid, target_pos in target_points.items():
            target_arr = np.array(target_pos)
            if nid not in self.current_render_pts:
                self.current_render_pts[nid] = target_arr.astype(float)
            else:
                # Interpolate: current = current + (target - current) * lerp
                self.current_render_pts[nid] += (target_arr - self.current_render_pts[nid]) * self.lerp_speed

        # 3. Render Nodes (Using persistent, singular numpy-backed scatter array)
        node_pts = []
        node_cols = []
        node_sizes = []

        # 4. Hide orphaned cones safely
        for nid, cone in self.cone_meshes.items():
            if nid not in self.current_render_pts:
                cone.hide()

        for nid, pos in self.current_render_pts.items():
            state = self.node_states.get(nid, 'MISSING')
            x, y, z = pos
            
            # Color Selector
            if state == 'ACTIVE':
                rgba = (0.0, 1.0, 0.25, 1.0) # Green
            elif state == 'DAMAGED':
                rgba = (1.0, 0.65, 0.0, 1.0) # Orange
            else:
                rgba = (0.5, 0.5, 0.5, 0.4) # Ghost Grey
                
            # Distinct Master vs Worker Geometric Shape (Via scatter dot sizing/coloring)
            if nid == 1:
                col = (0.0, 1.0, 1.0, 1.0) if state == 'ACTIVE' else rgba # Cyan Master
                node_sizes.append(25.0) # Larger size for Master Anchor
                node_cols.append(col)
            else:
                node_sizes.append(15.0) # Standard Worker
                node_cols.append(rgba)
                
            node_pts.append([x, y, z])
            
            # Scanned planet coverage Cone (Meshes are safer when we only transform, not delete)
            if state in ['ACTIVE', 'DAMAGED']:
                c_alpha = 0.2
                if self.is_ai:
                    cone_col = (1.0, 0.0, 1.0, c_alpha) # Magenta planning coverage
                else:
                    cone_col = (0.0, 1.0, 0.25, c_alpha) if state == 'ACTIVE' else (1.0, 0.65, 0.0, c_alpha)
                
                if nid not in self.cone_meshes:
                    cone = self._create_coverage_cone(0, 0, 0, cone_col)
                    self.cone_meshes[nid] = cone
                    self.view.addItem(cone)
                
                cone = self.cone_meshes[nid]
                cone.show()
                cone.resetTransform()
                cone.translate(x, y, z)
                cone.rotate(180, 1, 0, 0) # point downward
                # Avoid passing dynamic color into shader loop due to PyQtGraph bug, handle statically matching states
                # (PyQtGraph raises errors if you call setColor dynamically on active meshes in 3.13)
            elif nid in self.cone_meshes:
                self.cone_meshes[nid].hide()

        # Execute Node Array Update
        if node_pts:
            self.node_scatter.setData(pos=np.array(node_pts), color=np.array(node_cols), size=np.array(node_sizes))
            self.node_scatter.show()
        else:
            self.node_scatter.hide()

        # 4. Angular Separation Arcs & Mesh Logic
        arc_pts = []
        if 1 in self.current_render_pts:
            mx, my, mz = self.current_render_pts[1] # Master Anchor
            for nid, pos in self.current_render_pts.items():
                if nid == 1: continue 
                wx, wy, wz = pos
                
                if self.mode == "AI_CONTROL_SWARM":
                    # Mesh draws interconnected lines
                    for ox, oy, oz in self.current_render_pts.values():
                        if ox == wx and oy == wy: continue
                        if math.dist((wx,wy,wz), (ox,oy,oz)) < 5.0:
                            arc_pts.append([wx,wy,wz])
                            arc_pts.append([ox,oy,oz])
                else:
                    # Starburst vector logic
                    arc_pts.append([mx,my,mz])
                    arc_pts.append([wx,wy,wz])

        if arc_pts:
            self.arc_item.setData(pos=np.array(arc_pts), color=(0.0, 1.0, 1.0, 0.8), mode='lines')
            self.arc_item.show()
        else:
            self.arc_item.hide()
