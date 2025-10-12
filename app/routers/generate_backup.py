
from fastapi import APIRouter, UploadFile, File, Query, Body
from app.services import generate_ops
from app.services.hydrological_operations import HydrologicalOperations
from typing import Optional
import tempfile
import os

PROCESSED_FOLDER = "processed"
hydro_ops = HydrologicalOperations(PROCESSED_FOLDER)

router = APIRouter()

# Hydrological Operations Endpoints
@router.post("/fill-dem")
async def fill_dem(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Validate file type - accept KML files
    if not file.filename.lower().endswith(('.kml', '.kmz')):
        return {"error": "Invalid file type. Please upload a KML/KMZ file for boundary extraction."}
    
    # Save uploaded KML file to temporary location
    with tempfile.NamedTemporaryFile(suffix='.kml', delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        kml_path = tmp.name
    
    try:
        # Step 1: Process KML file to get boundary
        from app.services.utils import Utils
        utils = Utils(PROCESSED_FOLDER)
        boundary_path = utils.upload_kml(kml_path)
        
        # Step 2: Extract DEM using the boundary from KML
        dem_path = os.path.join(PROCESSED_FOLDER, "extracted_dem.tif")
        utils.extract_dem(boundary_path, dem_path, dem_type="srtm")
        
        # Step 3: Fill the extracted DEM
        result = hydro_ops.get_filled_dem(dem_path)
        return {"filled_dem_path": result, "boundary_path": boundary_path, "extracted_dem_path": dem_path}
    except Exception as e:
        return {"error": f"Error processing KML and DEM: {str(e)}"}
    finally:
        os.unlink(kml_path)

@router.post("/flow-direction")
async def flow_direction(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Validate file type - accept KML files
    if not file.filename.lower().endswith(('.kml', '.kmz')):
        return {"error": "Invalid file type. Please upload a KML/KMZ file for boundary extraction."}
    
    # Save uploaded KML file to temporary location
    with tempfile.NamedTemporaryFile(suffix='.kml', delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        kml_path = tmp.name
    
    try:
        # Step 1: Process KML file to get boundary
        from app.services.utils import Utils
        utils = Utils(PROCESSED_FOLDER)
        boundary_path = utils.upload_kml(kml_path)
        
        # Step 2: Extract DEM using the boundary from KML
        dem_path = os.path.join(PROCESSED_FOLDER, "extracted_dem_flow_dir.tif")
        utils.extract_dem(boundary_path, dem_path, dem_type="srtm")
        
        # Step 3: Fill DEM first (required for flow direction)
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        
        # Step 4: Calculate flow direction
        result = hydro_ops.get_flow_direction(filled_dem_path)
        return {"flow_direction_path": result, "filled_dem_path": filled_dem_path}
    except Exception as e:
        return {"error": f"Error processing flow direction: {str(e)}"}
    finally:
        os.unlink(kml_path)
from app.services.hydrological_operations import HydrologicalOperations
from typing import Optional
import tempfile
import os

PROCESSED_FOLDER = "processed"
hydro_ops = HydrologicalOperations(PROCESSED_FOLDER)

router = APIRouter()

# Hydrological Operations Endpoints
@router.post("/fill-dem")
async def fill_dem(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Validate file type - accept KML files
    if not file.filename.lower().endswith(('.kml', '.kmz')):
        return {"error": "Invalid file type. Please upload a KML/KMZ file for boundary extraction."}
    
    # Save uploaded KML file to temporary location
    with tempfile.NamedTemporaryFile(suffix='.kml', delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        kml_path = tmp.name
    
    try:
        # Step 1: Process KML file to get boundary
        from app.services.utils import Utils
        utils = Utils(PROCESSED_FOLDER)
        boundary_path = utils.upload_kml(kml_path)
        
        # Step 2: Extract DEM using the boundary from KML
        dem_path = os.path.join(PROCESSED_FOLDER, "extracted_dem.tif")
        utils.extract_dem(boundary_path, dem_path, dem_type="srtm")
        
        # Step 3: Fill the extracted DEM
        result = hydro_ops.get_filled_dem(dem_path)
        return {"filled_dem_path": result, "boundary_path": boundary_path, "extracted_dem_path": dem_path}
    except Exception as e:
        return {"error": f"Error processing KML and DEM: {str(e)}"}
    finally:
        os.unlink(kml_path)

@router.post("/flow-direction")
async def flow_direction(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded file to temporary location
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        filled_dem_path = tmp.name
    
    try:
        result = hydro_ops.get_flow_direction(filled_dem_path)
        return {"flow_direction_path": result}
    finally:
        os.unlink(filled_dem_path)

@router.post("/flow-accumulation")
async def flow_accumulation(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded file to temporary location
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        flow_dir_path = tmp.name
    
    try:
        result = hydro_ops.get_flow_accumulation(flow_dir_path)
        return {"flow_accumulation_path": result}
    finally:
        os.unlink(flow_dir_path)

@router.post("/dist-to-streams")
async def dist_to_streams(
    file: UploadFile = File(...),
    stream_raster: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded files to temporary locations
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp1:
        tmp1.write(await file.read())
        tmp1.flush()
        flow_dir_path = tmp1.name
    
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp2:
        tmp2.write(await stream_raster.read())
        tmp2.flush()
        stream_raster_path = tmp2.name
    
    try:
        result = hydro_ops.get_dist2streams(flow_dir_path, stream_raster_path)
        return {"dist_to_streams_path": result}
    finally:
        os.unlink(flow_dir_path)
        os.unlink(stream_raster_path)

@router.post("/stream-raster")
async def stream_raster(
    file: UploadFile = File(...),
    threshold: Optional[int] = Query(20),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded file to temporary location
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        flow_acc_path = tmp.name
    
    try:
        result = hydro_ops.get_stream_raster(flow_acc_path, threshold)
        return {"stream_raster_path": result}
    finally:
        os.unlink(flow_acc_path)

@router.post("/strahler-network")
async def strahler_network(
    filled_dem: UploadFile = File(...),
    flow_acc: UploadFile = File(...),
    flow_dir: UploadFile = File(...),
    stream_raster: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded files to temporary locations
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp1:
        tmp1.write(await filled_dem.read())
        tmp1.flush()
        filled_dem_path = tmp1.name
    
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp2:
        tmp2.write(await flow_acc.read())
        tmp2.flush()
        flow_acc_path = tmp2.name
    
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp3:
        tmp3.write(await flow_dir.read())
        tmp3.flush()
        flow_dir_path = tmp3.name
    
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp4:
        tmp4.write(await stream_raster.read())
        tmp4.flush()
        stream_raster_path = tmp4.name
    
    try:
        result = hydro_ops.get_strahler_network(filled_dem_path, flow_acc_path, flow_dir_path, stream_raster_path)
        return result
    finally:
        os.unlink(filled_dem_path)
        os.unlink(flow_acc_path)
        os.unlink(flow_dir_path)
        os.unlink(stream_raster_path)

@router.post("/twi")
async def twi(
    slope: UploadFile = File(...),
    flow_acc: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded files to temporary locations
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp1:
        tmp1.write(await slope.read())
        tmp1.flush()
        slope_path = tmp1.name
    
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp2:
        tmp2.write(await flow_acc.read())
        tmp2.flush()
        flow_acc_path = tmp2.name
    
    try:
        result = hydro_ops.get_twi(slope_path, flow_acc_path)
        return {"twi_path": result}
    finally:
        os.unlink(slope_path)
        os.unlink(flow_acc_path)

@router.post("/spi")
async def spi(
    slope: UploadFile = File(...),
    flow_acc: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded files to temporary locations
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp1:
        tmp1.write(await slope.read())
        tmp1.flush()
        slope_path = tmp1.name
    
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp2:
        tmp2.write(await flow_acc.read())
        tmp2.flush()
        flow_acc_path = tmp2.name
    
    try:
        result = hydro_ops.get_spi(slope_path, flow_acc_path)
        return {"spi_path": result}
    finally:
        os.unlink(slope_path)
        os.unlink(flow_acc_path)

@router.post("/curvature")
async def curvature(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    # Save uploaded file to temporary location
    with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp:
        tmp.write(await file.read())
        tmp.flush()
        dem_path = tmp.name
    
    try:
        result = hydro_ops.get_curvature(dem_path)
        return result
    finally:
        os.unlink(dem_path)

@router.post("/buffer")
async def generate_buffer(
    file: UploadFile = File(...),
    distance: float = Query(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    return generate_ops.generate_buffer(await file.read(), distance, mode, fileDownload)

@router.post("/square-grid")
async def square_grid(file: UploadFile = File(...), cell_size: float = Query(...), mode: Optional[str] = Query(None), fileDownload: Optional[str] = Query(None)):
    return generate_ops.generate_square_grid(await file.read(), cell_size, mode)

@router.post("/points-grid")
async def points_grid(file: UploadFile = File(...), cell_size: float = Query(...), mode: Optional[str] = Query(None), fileDownload: Optional[str] = Query(None)):
    return generate_ops.generate_points_grid(await file.read(), cell_size, mode)

@router.post("/outer-most-boundary")
async def outer_most_boundary(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    return generate_ops.generate_outer_most_boundary(await file.read(), mode, fileDownload)

@router.post("/digital-elevation-model")
async def digital_elevation_model(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    api_key: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    return generate_ops.generate_digital_elevation_model(await file.read(), mode, api_key, fileDownload)

@router.post("/contours")
async def generate_contours(file: UploadFile = File(...), interval: float = Query(...), mode: Optional[str] = Query(None), fileDownload: Optional[str] = Query(None)):
    return generate_ops.generate_contours(await file.read(), interval, mode)

@router.post("/streams")
async def generate_streams(file: UploadFile = File(...), mode: Optional[str] = Query(None), fileDownload: Optional[str] = Query(None)):
    return generate_ops.generate_streams(await file.read(), mode)

@router.post("/solar-radiation-index")
async def solar_radiation_index(file: UploadFile = File(...), mode: Optional[str] = Query(None), fileDownload: Optional[str] = Query(None)):
    return generate_ops.generate_solar_radiation_index(await file.read(), mode)
