# app.py - Streamlit UI for Advanced Sector API

import streamlit as st
import requests
import json
import pandas as pd

# =========================================================================
# !!! IMPORTANT !!!
# 1. REPLACE THIS WITH THE PUBLIC URL OF YOUR PERMANENTLY HOSTED FASTAPI API.
API_BASE_URL = "YOUR_PERMANENT_FASTAPI_URL/api/v2"
# 2. Use the same API key
API_KEY = "YourSecureColabKey456" 
# =========================================================================

st.set_page_config(layout="wide", title="Advanced Sector Geometry Analyzer", initial_sidebar_state="expanded")

st.title("📐 Advanced Sector Geometry & Analysis")
st.markdown("Use the controls below to analyze the annular sector geometry and room divisions.")

# --- SIDEBAR INPUTS ---

with st.sidebar:
    st.header("1. Core Geometry (cm / degrees)")
    L = st.number_input("Arc Length (L) cm", min_value=10.0, value=2000.0, step=50.0)
    B = st.number_input("Breadth (B) cm", min_value=10.0, value=600.0, step=50.0)
    theta_deg = st.slider("Angle (θ) degrees", 1, 180, 90, step=5)
    
    st.header("2. Analysis Mode")
    analysis_mode = st.radio("Select Calculation Type", ["Proportion-Based", "Area-Based (Reverse)", "Feasibility Check"])

    st.header("3. API Key")
    st.text_input("X-API-KEY", value=API_KEY, type="password", key="api_key_input")
    
# --- MAIN APPLICATION VIEWS ---

# Helper function to call the API
def call_api(endpoint, method, payload=None, params=None):
    headers = {"X-API-KEY": st.session_state.api_key_input, "Content-Type": "application/json"}
    url = f"{API_BASE_URL}{endpoint}"
    
    try:
        if method == "POST":
            response = requests.post(url, data=json.dumps(payload), headers=headers)
        else: # GET
            response = requests.get(url, params=params, headers=headers)
            
        if response.status_code == 200:
            return response.json()
        else:
            error_details = response.json().get("detail", f"Status {response.status_code}")
            st.error(f"API Error: {error_details}")
            return None
            
    except requests.exceptions.ConnectionError:
        st.error(f"🚨 Connection Error: Could not reach the API at {API_BASE_URL}. Check your hosted API.")
        return None

# --- UI LOGIC ---

if analysis_mode == "Proportion-Based":
    st.subheader("Standard Room Division (Mode 1)")
    
    col_r1, col_r2, col_r3 = st.columns(3)
    with col_r1:
        n_rooms = st.slider("Number of Rooms", 1, 10, 3, step=1)
    with col_r2:
        mode = st.selectbox("Division Mode", ["radial", "tangential", "custom"])
    
    proportions_str = ""
    proportions = None
    if mode == "custom":
        with col_r3:
            proportions_str = st.text_input("Custom Ratios (e.g., 0.5,0.3,0.2)", value="0.5,0.5")

        try:
            if proportions_str:
                proportions = [float(p.strip()) for p in proportions_str.split(',') if p.strip()]
                if len(proportions) != n_rooms:
                    st.warning(f"Custom mode requires {n_rooms} ratios. Please adjust.")
                    st.stop()
        except ValueError:
            st.error("Invalid format for custom ratios. Use numbers separated by commas.")
            st.stop()
            
    if st.button("RUN PROPORTION ANALYSIS"):
        payload = {
            "L": L, "B": B, "theta_deg": theta_deg,
            "n_rooms": n_rooms, "mode": mode, "proportions": proportions
        }
        with st.spinner('Running standard analysis...'):
            results = call_api("/analysis/rooms", "POST", payload)
            
        if results:
            st.success("Analysis Complete!")
            st.subheader("Core Geometry")
            st.json(results["geometry"])
            st.subheader("Room Area Breakdown (cm²)")
            df = pd.DataFrame(results["rooms"]).set_index('room_id').fillna('-')
            st.dataframe(df, use_container_width=True)

            # Feature C: WKT Export (Optional)
            wkt_result = call_api("/export/wkt", "GET", params={"L": L, "B": B, "theta_deg": theta_deg})
            if wkt_result:
                st.markdown("---")
                st.subheader("GIS/CAD Export (WKT)")
                st.code(wkt_result['wkt_string'][:250] + "...") # Show only a snippet

# ----------------------------------------------------------------------------------

elif analysis_mode == "Area-Based (Reverse)":
    st.subheader("Reverse Calculation (Mode 2) - Solve for Angles based on Area")
    
    st.info("💡 Enter your desired area for each room. The API will calculate the angle required.")
    
    # Simple UI for area input (can be improved with dynamic inputs)
    target_areas_str = st.text_area("Target Room Areas (cm²) - Comma Separated", "100000, 50000, 50000")
    
    try:
        target_areas = [float(a.strip()) for a in target_areas_str.split(',') if a.strip()]
    except ValueError:
        st.error("Invalid format for areas. Use numbers separated by commas.")
        target_areas = []

    if st.button("RUN REVERSE ANALYSIS"):
        if not target_areas:
            st.warning("Please enter at least one target area.")
            st.stop()
            
        payload = {
            "L": L, "B": B, "theta_deg": theta_deg,
            "target_areas": target_areas
        }
        
        with st.spinner('Running reverse analysis...'):
            results = call_api("/analysis/rooms_by_area", "POST", payload)

        if results:
            st.success("Reverse Analysis Complete!")
            st.subheader(f"Total Area: {results['geometry_area']:.2f} cm²")
            st.subheader("Room Geometry Results")
            df = pd.DataFrame(results["rooms"]).set_index('room_id')
            st.dataframe(df, use_container_width=True)
            st.info("The calculated angles (dθ) sum up to the total sector angle.")

# ----------------------------------------------------------------------------------

elif analysis_mode == "Feasibility Check":
    st.subheader("Geometry Validation (Mode 3) - Quality Checks")
    
    min_wall_thickness = st.number_input("Minimum Required Wall Thickness (cm)", value=15.0, min_value=1.0)
    
    if st.button("RUN FEASIBILITY CHECK"):
        params = {"L": L, "B": B, "theta_deg": theta_deg, "min_wall_thickness": min_wall_thickness}
        
        with st.spinner('Running validation checks...'):
            results = call_api("/validate/geometry", "GET", params=params)

        if results:
            st.subheader("Feasibility Results")
            if results["valid"]:
                st.success(f"✅ VALID: {results['reason']}")
            else:
                st.error(f"❌ INVALID: {results['reason']}")
                