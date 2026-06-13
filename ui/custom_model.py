from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QVector3D
import pyqtgraph.opengl as gl
import numpy as np

class CustomSatModel(gl.GLViewWidget):
    """
    Template for User's Custom 3D Model.
    Replace the 'self.model' geometry with your own code (e.g., STL/OBJ loader).
    """
    def __init__(self):
        super().__init__()
        self.setCameraPosition(distance=10)
        self.setBackgroundColor('#0A0A0F')
        
        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0
        
        # --- LOAD CUSTOM OBJ MODEL ---
        obj_path = "Model/Untitled.obj"
        try:
            # Try absolute path based on project root assumption or relative
            import os
            if not os.path.exists(obj_path):
                # Fallback to absolute if running from project root which is c:\Codes\NOVASAT 2.0
                obj_path = os.path.join(os.getcwd(), "Model", "Untitled.obj")
                
            self.model = self.load_obj(obj_path)
            if self.model:
                 self.addItem(self.model)
            else:
                 raise Exception("Model load failed")
                 
        except Exception as e:
            print(f"[ERROR] Could not load model: {e}. Falling back to pyramid.")
            self.create_default_pyramid()

        # Add Axes for Orientation Reference (X=R, Y=G, Z=B)
        self.addItem(gl.GLAxisItem(size=QVector3D(3,3,3)))
        
    def create_default_pyramid(self):
        # ... (Pyramid fallback logic) ...
        vertexes = np.array([[0, 0, 2], [1, 1, 0], [1, -1, 0], [-1, -1, 0], [-1, 1, 0]])
        faces = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], [1, 2, 3], [1, 3, 4]])
        self.model = gl.GLMeshItem(vertexes=vertexes, faces=faces, drawFaces=True, drawEdges=True, 
                                 color=(0, 1, 1, 0.3), edgeColor=(0, 1, 1, 1), shader='balloon')
        self.addItem(self.model)

    def load_obj(self, filename):
        """Simple OBJ Parser."""
        verts = []
        faces = []
        
        try:
            with open(filename, 'r') as f:
                for line in f:
                    if line.startswith('#'): continue
                    parts = line.split()
                    if not parts: continue
                    
                    if parts[0] == 'v':
                        verts.append([float(x) for x in parts[1:4]])
                    elif parts[0] == 'f':
                        # Handle f v1 v2 v3 ... and f v1/vt1/vn1 ...
                        face_idxs = []
                        for p in parts[1:]:
                            # Extract vertex index (first number)
                            v_idx = int(p.split('/')[0])
                            # OBJ is 1-based, convert to 0-based
                            face_idxs.append(v_idx - 1)
                        
                        # Triangulate (Fan)
                        # (0, 1, 2), (0, 2, 3), ...
                        for i in range(1, len(face_idxs) - 1):
                            faces.append([face_idxs[0], face_idxs[i], face_idxs[i+1]])
                            
            if not verts or not faces:
                return None
                
            v_data = np.array(verts)
            f_data = np.array(faces)
            
            # --- Auto-Centering & Scaling ---
            # Center at (0,0,0)
            center = v_data.mean(axis=0)
            v_data -= center
            
            # Scale to fit in ~4 units box
            max_range = np.abs(v_data).max()
            if max_range > 0:
                scale_factor = 2.0 / max_range
                v_data *= scale_factor
                
            # Create Mesh
            mesh = gl.GLMeshItem(vertexes=v_data, faces=f_data, 
                                 drawFaces=True, drawEdges=True, 
                                 color=(0.8, 0.8, 1.0, 0.5), # Light Blue Tint
                                 edgeColor=(0.2, 0.2, 0.2, 1), # Dark Edges
                                 shader='balloon', 
                                 computeNormals=True)
            return mesh
            
        except Exception as e:
            print(f"[OBJ LOAD ERROR] {e}")
            return None
        
    def set_rotation(self, r, p, y):
        """
        Updates the model orientation.
        Inputs are in degrees.
        """
        # Store for internal use if needed
        self.roll = r
        self.pitch = p
        self.yaw = y
        
        self.update_mesh()
        
    def update_mesh(self):
        """Applies rotation to the model."""
        
        # Reset Transform to Identity (0,0,0)
        self.model.resetTransform()
        
        # Apply Rotations (Order Matters! Yaw -> Pitch -> Roll usually for Euler)
        # Verify your sensor frame vs visualizer frame:
        # MPU usually gives: Pitch (Y), Roll (X), Yaw (Z)
        
        self.model.rotate(self.yaw,   0, 0, 1) # Z-Axis (Yaw)
        self.model.rotate(self.pitch, 0, 1, 0) # Y-Axis (Pitch)
        self.model.rotate(self.roll,  1, 0, 0) # X-Axis (Roll)
        
    def load_stl(self, filename):
        """Helper to load STL if needed (Requires numpy-stl or custom parser)"""
        # Implement STL loading here if you have a file
        pass

    def set_gray(self, active):
        """
        Sets the model to gray (offline mode) or restores color.
        """
        if active:
            self.model.setColor((0.3, 0.3, 0.3, 0.5))
        else:
            self.model.setColor((0.8, 0.8, 1.0, 0.5))
