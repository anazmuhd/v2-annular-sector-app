# main.py - FastAPI Backend with Advanced Features

import math
import numpy as np
import json
from typing import List, Optional, Dict
from fastapi import FastAPI, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from wkt import dumps as wkt_dumps # Using a mock/concept, as full WKT lib is complex

# --- CONFIGURATION ---
SECRET_API_KEY = "YourSecureColabKey456"

# --- CORE GEOMETRY FUNCTIONS ---

def annular_sector_geometry(L, B, theta_deg):
    """Computes R, r, and Area."""
    if L <= 0 or B <= 0 or theta_deg <= 0 or theta_deg > 180:
        raise ValueError("L, B must be positive, and Theta must be between 0 and 180.")
    
    theta = math.radians(theta_deg)
    r = L / theta - B / 2
    R = r + B
    
    if r <= 0:
        raise ValueError("Invalid geometry: Inner radius (r) is zero or negative.")
        
    area = 0.5 * theta * (R**2 - r**2)
    return {"inner_radius": r, "outer_radius": R, "theta_rad": theta, "theta_deg": theta_deg, "area": area}

def calculate_room_areas(L, B, theta_deg, mode: str, n_rooms: int, proportions: Optional[List[float]] = None):
    """Calculates the area distribution based on mode."""
    g = annular_sector_geometry(L, B, theta_deg)
    r, R, t = g["inner_radius"], g["outer_radius"], g["theta_rad"]
    rooms = []
    
    # Logic for radial, tangential, and custom divisions (as before)
    if mode in ("radial", "custom"):
        if mode == "radial": proportions = [1 / n_rooms] * n_rooms
        if proportions is None: raise ValueError("Custom mode requires 'proportions'.")
        sum_p = sum(proportions)
        if abs(sum_p - 1) > 1e-6: proportions = [p / sum_p for p in proportions]
        start_angle = 0
        for i, p in enumerate(proportions):
            dtheta = p * t
            area = 0.5 * (R**2 - r**2) * dtheta
            rooms.append({
                "room_id": f"R{i+1}", "mode": "radial", "proportion": p, 
                "angle_deg": round(math.degrees(dtheta), 2), "area": round(area, 2)
            })
            start_angle += dtheta
    
    elif mode == "tangential":
        dr = (R - r) / n_rooms
        for i in range(n_rooms):
            r1, r2 = r + i * dr, r + (i + 1) * dr
            area = 0.5 * t * (r2**2 - r1**2)
            rooms.append({
                "room_id": f"R{i+1}", "mode": "tangential", "inner_r": round(r1, 2),
                "outer_r": round(r2, 2), "area": round(area, 2)
            })
    
    return rooms

def calculate_geometry_for_areas(L, B, theta_deg, target_areas: List[float]):
    """Feature A: Reverse Calculation - Calculates room geometry based on target areas."""
    g = annular_sector_geometry(L, B, theta_deg)
    r, R, t = g["inner_radius"], g["outer_radius"], g["theta_rad"]
    total_area = g["area"]
    rooms = []

    # 1. Radial Division (The easiest reverse calculation)
    if not all(area >= 0 for area in target_areas):
         raise ValueError("All target areas must be non-negative.")
         
    sum_target = sum(target_areas)
    if abs(sum_target - total_area) > 1e-6:
        # Scale areas to match total geometry area, then calculate proportion
        proportions = [area / sum_target for area in target_areas]
        
    start_angle = 0
    for i, target in enumerate(target_areas):
        prop = target / sum_target # Proportion of the whole area
        dtheta = prop * t
        
        rooms.append({
            "room_id": f"R{i+1}", 
            "area_requested": round(target, 2),
            "area_calculated": round(prop * total_area, 2), # Area after normalization
            "angle_deg": round(math.degrees(dtheta), 2),
            "start_angle_deg": round(math.degrees(start_angle), 2),
            "end_angle_deg": round(math.degrees(start_angle + dtheta), 2),
        })
        start_angle += dtheta
        
    return rooms, round(total_area, 2)

# --- Feature C: GeoJSON/WKT Export ---

def get_sector_wkt(r, R, theta_deg):
    """
    Creates a simple WKT representation of the annular sector.
    For simplicity, approximates the arcs with many points.
    """
    theta_rad = math.radians(theta_deg)
    num_points = 50
    angles = np.linspace(0, theta_rad, num_points)
    
    # Outer arc points
    x_outer = R * np.cos(angles)
    y_outer = R * np.sin(angles)
    
    # Inner arc points (reversed)
    x_inner = r * np.cos(angles)[::-1]
    y_inner = r * np.sin(angles)[::-1]
    
    # Combined coordinates (Outer -> End of inner -> Start of inner -> Close)
    x_coords = np.concatenate([x_outer, x_inner, [x_outer[0]]])
    y_coords = np.concatenate([y_outer, y_inner, [y_outer[0]]])
    
    coords = [(x, y) for x, y in zip(x_coords, y_coords)]
    
    # NOTE: Actual WKT generation would use a dedicated library like Shapely.
    # We provide a conceptual string here.
    coords_str = ", ".join([f"{x:.2f} {y:.2f}" for x, y in coords])
    return f"POLYGON (({coords_str}))"


# --- AUTHENTICATION ---
def verify_api_key(x_api_key: str = Header(None)):
    """Dependency for API key authentication."""
    if x_api_key != SECRET_API_KEY:
        raise HTTPException(
            status_code=401,
            detail={"error": "Unauthorized", "message": "Missing or invalid X-API-KEY."}
        )
    return True

# --- DATA MODELS (Pydantic) ---

class GeometryParams(BaseModel):
    L: float = Field(..., description="Outer Arc Length (L) in cm.", gt=0)
    B: float = Field(..., description="Breadth (R-r) in cm.", gt=0)
    theta_deg: float = Field(..., description="Central Angle (theta) in degrees (0 to 180).", gt=0, le=180)

class RoomAnalysisRequest(GeometryParams):
    n_rooms: int = Field(3, description="Number of rooms to divide the sector into.", gt=0)
    mode: str = Field("radial", description="Division mode: 'radial', 'tangential', or 'custom'.")
    proportions: Optional[List[float]] = Field(None, description="List of room proportions (only for 'custom' mode).")

class AreaAnalysisRequest(GeometryParams):
    target_areas: List[float] = Field(..., description="List of target areas (cm²) for each room.")

class GeometryResult(GeometryParams):
    inner_radius: float
    outer_radius: float
    area: float
    unit: str = "cm²"

class RoomData(BaseModel):
    room_id: str
    area: float
    mode: str
    angle_deg: Optional[float] = None

class AnalysisResult(BaseModel):
    geometry: GeometryResult
    rooms: List[RoomData]
    total_rooms: int

class ReverseRoomData(BaseModel):
    room_id: str
    area_requested: float
    area_calculated: float
    angle_deg: float
    start_angle_deg: float
    end_angle_deg: float

class ReverseAnalysisResult(BaseModel):
    geometry_area: float
    rooms: List[ReverseRoomData]

# --- FASTAPI APP ---
app = FastAPI(
    title="Sector Geometry API (v2.0)",
    description="Advanced programmatic interface for architectural analysis.",
    version="2.0"
)

# --- ENDPOINTS ---

@app.get("/", summary="API Status")
def root():
    return {"message": "Sector Geometry API v2.0 is running."}

@app.post("/api/v2/analysis/rooms", response_model=AnalysisResult, summary="1. Standard Room Division (Proportion-Based)")
def analyze_rooms(request_data: RoomAnalysisRequest, authenticated: bool = Depends(verify_api_key)):
    try:
        g = annular_sector_geometry(request_data.L, request_data.B, request_data.theta_deg)
        rooms = calculate_room_areas(request_data.L, request_data.B, request_data.theta_deg,
                                     request_data.mode, request_data.n_rooms, request_data.proportions)
        
        return AnalysisResult(
            geometry=GeometryResult(**g), rooms=rooms, total_rooms=len(rooms)
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Validation Error: {e}")

# --- FEATURE A: REVERSE CALCULATION ---
@app.post("/api/v2/analysis/rooms_by_area", response_model=ReverseAnalysisResult, summary="2. Reverse Calculation (Area-Based Division)")
def analyze_rooms_by_area(request_data: AreaAnalysisRequest, authenticated: bool = Depends(verify_api_key)):
    """Accepts target areas and returns the necessary geometry (radial angles) to achieve them."""
    try:
        rooms, total_area = calculate_geometry_for_areas(
            request_data.L, request_data.B, request_data.theta_deg, request_data.target_areas
        )
        return ReverseAnalysisResult(geometry_area=total_area, rooms=rooms)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Validation Error: {e}")

# --- FEATURE C: WKT EXPORT ---
@app.get("/api/v2/export/wkt", summary="3. Export WKT Geometry String", response_model=Dict[str, str])
def export_wkt(L: float, B: float, theta_deg: float, authenticated: bool = Depends(verify_api_key)):
    """Retrieves the geometry and exports the sector perimeter as a WKT string for GIS/CAD integration."""
    try:
        g = annular_sector_geometry(L, B, theta_deg)
        wkt_string = get_sector_wkt(g['inner_radius'], g['outer_radius'], theta_deg)
        return {"wkt_string": wkt_string}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Validation Error: {e}")

# --- FEATURE D: GEOMETRY VALIDATION (Quality Checks) ---
@app.get("/api/v2/validate/geometry", summary="4. Geometry Feasibility & Quality Check")
def validate_geometry(L: float, B: float, theta_deg: float, min_wall_thickness: float = 15.0, authenticated: bool = Depends(verify_api_key)):
    """Checks the feasibility of the geometry against structural constraints."""
    try:
        g = annular_sector_geometry(L, B, theta_deg)
        
        if g['inner_radius'] < min_wall_thickness:
            return {"valid": False, "reason": f"Inner radius ({g['inner_radius']:.2f} cm) is less than the minimum structural thickness ({min_wall_thickness} cm)."}
        if B < min_wall_thickness * 2: # Example rule: Breadth must be at least twice the wall thickness
            return {"valid": False, "reason": f"Breadth ({B} cm) is too narrow for standard wall construction."}
            
        return {"valid": True, "reason": "Geometry meets minimum structural feasibility checks."}
        
    except ValueError as e:
        return {"valid": False, "reason": f"Geometric calculation failure: {e}"}

# --- FEATURE E: BATCH PROCESSING ---
@app.post("/api/v2/analysis/batch", summary="5. Batch Processing (List of Analysis Requests)")
def batch_analysis(requests: List[RoomAnalysisRequest], authenticated: bool = Depends(verify_api_key)):
    """Processes a list of standard room analysis requests in one go."""
    results = []
    if len(requests) > 100:
        raise HTTPException(status_code=400, detail="Batch size limited to 100 requests.")
        
    for i, req in enumerate(requests):
        try:
            g = annular_sector_geometry(req.L, req.B, req.theta_deg)
            rooms = calculate_room_areas(req.L, req.B, req.theta_deg, req.mode, req.n_rooms, req.proportions)
            results.append({
                "request_index": i,
                "status": "success",
                "result": AnalysisResult(**{"geometry": GeometryResult(**g), "rooms": rooms, "total_rooms": len(rooms)}).dict()
            })
        except Exception as e:
             results.append({
                "request_index": i,
                "status": "failure",
                "error": str(e)
            })
            
    return {"batch_results": results}
    