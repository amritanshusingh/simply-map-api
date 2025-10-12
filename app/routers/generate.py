from fastapi import APIRouter, UploadFile, File, Query, Body
from fastapi.responses import FileResponse
from app.services import generate_ops
from app.services.hydrological_operations import HydrologicalOperations
from app.services.forestry_tools import ForestryTools
from app.services.terrain_analysis import TerrainAnalysis
from app.services.raster_processing import RasterProcessing
from app.services.vector_processing import VectorProcessing
from typing import Optional, List
import tempfile
import os
import zipfile

PROCESSED_FOLDER = "processed"
UPLOADS_FOLDER = "uploads"
hydro_ops = HydrologicalOperations(PROCESSED_FOLDER)
forestry_ops = ForestryTools(PROCESSED_FOLDER, UPLOADS_FOLDER)
terrain_ops = TerrainAnalysis(PROCESSED_FOLDER, UPLOADS_FOLDER)
raster_ops = RasterProcessing(PROCESSED_FOLDER)
vector_ops = VectorProcessing(PROCESSED_FOLDER)

router = APIRouter()

# Helper function for KML to DEM processing
async def process_kml_to_dem(file: UploadFile, dem_filename: str):
    """Convert KML file to DEM using boundary extraction and API download"""
    # Validate file type - accept KML files
    if not file.filename.lower().endswith(('.kml', '.kmz')):
        raise ValueError("Invalid file type. Please upload a KML/KMZ file for boundary extraction.")
    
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
        dem_path = os.path.join(PROCESSED_FOLDER, dem_filename)
        utils.extract_dem(boundary_path, dem_path, dem_type="srtm")
        
        return dem_path, boundary_path
    finally:
        if os.path.exists(kml_path):
            os.unlink(kml_path)

# Hydrological Operations Endpoints
@router.post("/fill-dem")
async def fill_dem(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_fill.tif")
        result = hydro_ops.get_filled_dem(dem_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="filled_dem.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"filled_dem_path": result, "boundary_path": boundary_path, "extracted_dem_path": dem_path}
    except Exception as e:
        return {"error": f"Error processing fill-dem: {str(e)}"}

@router.post("/flow-direction")
async def flow_direction(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_flow_dir.tif")
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        result = hydro_ops.get_flow_direction(filled_dem_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="flow_direction.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"flow_direction_path": result, "filled_dem_path": filled_dem_path, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing flow-direction: {str(e)}"}

@router.post("/flow-accumulation")
async def flow_accumulation(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_flow_acc.tif")
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        flow_dir_path = hydro_ops.get_flow_direction(filled_dem_path)
        result = hydro_ops.get_flow_accumulation(flow_dir_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="flow_accumulation.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"flow_accumulation_path": result, "flow_direction_path": flow_dir_path, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing flow-accumulation: {str(e)}"}

@router.post("/stream-raster")
async def stream_raster(
    file: UploadFile = File(...),
    threshold: Optional[int] = Query(20),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_stream.tif")
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        flow_dir_path = hydro_ops.get_flow_direction(filled_dem_path)
        flow_acc_path = hydro_ops.get_flow_accumulation(flow_dir_path)
        result = hydro_ops.get_stream_raster(flow_acc_path, threshold)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="stream_raster.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"stream_raster_path": result, "flow_accumulation_path": flow_acc_path, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing stream-raster: {str(e)}"}

@router.post("/dist-to-streams")
async def dist_to_streams(
    file: UploadFile = File(...),
    threshold: Optional[int] = Query(20),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_dist_streams.tif")
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        flow_dir_path = hydro_ops.get_flow_direction(filled_dem_path)
        flow_acc_path = hydro_ops.get_flow_accumulation(flow_dir_path)
        stream_raster_path = hydro_ops.get_stream_raster(flow_acc_path, threshold)
        result = hydro_ops.get_dist2streams(flow_dir_path, stream_raster_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="dist_to_streams.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"dist_to_streams_path": result, "stream_raster_path": stream_raster_path, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing dist-to-streams: {str(e)}"}

@router.post("/strahler-network")
async def strahler_network(
    file: UploadFile = File(...),
    threshold: Optional[int] = Query(20),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_strahler.tif")
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        flow_dir_path = hydro_ops.get_flow_direction(filled_dem_path)
        flow_acc_path = hydro_ops.get_flow_accumulation(flow_dir_path)
        stream_raster_path = hydro_ops.get_stream_raster(flow_acc_path, threshold)
        result = hydro_ops.get_strahler_network(filled_dem_path, flow_acc_path, flow_dir_path, stream_raster_path)
        
        # If download is requested, create a zip file with all outputs
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            import tempfile
            import zipfile
            import glob
            
            # Create a temporary zip file
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip:
                zip_path = tmp_zip.name
                
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                for key, path in result.items():
                    if os.path.exists(path):
                        zipf.write(path, os.path.basename(path))
                        
                        # If it's a shapefile, include all supporting files
                        if path.endswith('.shp'):
                            base_name = path[:-4]  # Remove .shp extension
                            supporting_files = [
                                base_name + '.dbf',
                                base_name + '.prj', 
                                base_name + '.shx',
                                base_name + '.cpg'  # Sometimes present
                            ]
                            for support_file in supporting_files:
                                if os.path.exists(support_file):
                                    zipf.write(support_file, os.path.basename(support_file))
            
            return FileResponse(
                zip_path, 
                filename="strahler_network.zip", 
                media_type="application/zip"
            )
        
        return {"strahler_network": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing strahler-network: {str(e)}"}

@router.post("/twi")
async def twi(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_twi.tif")
        # Generate slope from DEM (you may need to add this method to hydrological_operations)
        from app.services.utils import Utils
        utils = Utils(PROCESSED_FOLDER)
        slope_path = os.path.join(PROCESSED_FOLDER, "slope_twi.tif")
        # For now, using DEM as slope - you should implement proper slope calculation
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        flow_dir_path = hydro_ops.get_flow_direction(filled_dem_path)
        flow_acc_path = hydro_ops.get_flow_accumulation(flow_dir_path)
        result = hydro_ops.get_twi(dem_path, flow_acc_path)  # Using DEM instead of slope for now
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="twi.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"twi_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing twi: {str(e)}"}

@router.post("/spi")
async def spi(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_spi.tif")
        # Generate slope from DEM (you may need to add this method to hydrological_operations)
        filled_dem_path = hydro_ops.get_filled_dem(dem_path)
        flow_dir_path = hydro_ops.get_flow_direction(filled_dem_path)
        flow_acc_path = hydro_ops.get_flow_accumulation(flow_dir_path)
        result = hydro_ops.get_spi(dem_path, flow_acc_path)  # Using DEM instead of slope for now
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="spi.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"spi_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing spi: {str(e)}"}

@router.post("/curvature")
async def curvature(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_curvature.tif")
        result = hydro_ops.get_curvature(dem_path)
        
        # If download is requested, create a zip file with both curvature outputs
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            import tempfile
            import zipfile
            
            # Create a temporary zip file
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip:
                zip_path = tmp_zip.name
                
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                for key, path in result.items():
                    if os.path.exists(path):
                        zipf.write(path, os.path.basename(path))
            
            return FileResponse(
                zip_path, 
                filename="curvature.zip", 
                media_type="application/zip"
            )
        
        return {"curvature": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing curvature: {str(e)}"}

# Original generate_ops endpoints (unchanged)
@router.post("/buffer")
async def generate_buffer(
    file: UploadFile = File(...),
    distance: float = Query(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    return generate_ops.generate_buffer(await file.read(), distance, mode, fileDownload)


@router.post("/outer-most-boundary")
async def outer_most_boundary(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    return generate_ops.generate_outer_most_boundary(await file.read(), mode, fileDownload)


# ===== FORESTRY TOOLS ENDPOINTS =====

# ===== TERRAIN ANALYSIS ENDPOINTS =====

@router.post("/terrain-contours")
async def terrain_contours(
    file: UploadFile = File(...),
    contour_interval: float = Query(10.0, description="Contour interval in meters"),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Generate contour lines from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_contours.tif")
        output_shp_path = os.path.join(PROCESSED_FOLDER, "contours.shp")
        output_kml_path = os.path.join(PROCESSED_FOLDER, "contours.kml")
        
        shp_result, kml_result = terrain_ops.get_contours(
            boundary_path, contour_interval, output_shp_path, output_kml_path
        )
        
        # If download is requested, create a zip file with all outputs
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            import tempfile
            import zipfile
            
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip:
                zip_path = tmp_zip.name
                
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                # Add shapefile and supporting files
                if os.path.exists(shp_result):
                    zipf.write(shp_result, os.path.basename(shp_result))
                    base_name = shp_result[:-4]  # Remove .shp extension
                    supporting_files = [
                        base_name + '.dbf',
                        base_name + '.prj', 
                        base_name + '.shx',
                        base_name + '.cpg'
                    ]
                    for support_file in supporting_files:
                        if os.path.exists(support_file):
                            zipf.write(support_file, os.path.basename(support_file))
                
                # Add KML file
                if os.path.exists(kml_result):
                    zipf.write(kml_result, os.path.basename(kml_result))
            
            return FileResponse(
                zip_path, 
                filename="terrain_contours.zip", 
                media_type="application/zip"
            )
        
        return {"contours_shp": shp_result, "contours_kml": kml_result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing terrain contours: {str(e)}"}

@router.post("/terrain-elevation-profile")
async def terrain_elevation_profile(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Generate elevation profile from KML boundary (line or polygon)"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_profile.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "elevation_profile")
        result = terrain_ops.get_elevation_profile(boundary_path, output_path)
        
        # If download is requested, create a zip file with all outputs
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            import tempfile
            import zipfile
            import glob
            
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip:
                zip_path = tmp_zip.name
                
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                # Add all files that start with the output path
                for file_path in glob.glob(output_path + "*"):
                    if os.path.exists(file_path):
                        zipf.write(file_path, os.path.basename(file_path))
            
            return FileResponse(
                zip_path, 
                filename="elevation_profile.zip", 
                media_type="application/zip"
            )
        
        return {"elevation_profile_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing elevation profile: {str(e)}"}

# ===== RASTER PROCESSING ENDPOINTS =====

@router.post("/raster-classification")
async def raster_classification(
    raster_file: UploadFile = File(..., description="Raster file to classify"),
    rules: str = Query(..., description="Classification rules (e.g., '10-20:1,21-30:2,31-40:3')"),
    fileDownload: Optional[str] = Query(None)
):
    """Perform raster reclassification using specified rules"""
    try:
        # Validate raster file type
        if not raster_file.filename.lower().endswith(('.tif', '.tiff', '.geotiff')):
            raise ValueError("Invalid file type. Please upload a TIFF/GeoTIFF raster file.")
        
        # Save uploaded raster file
        raster_path = os.path.join(PROCESSED_FOLDER, f"input_raster_{raster_file.filename}")
        with open(raster_path, "wb") as f:
            f.write(await raster_file.read())
        
        # Define output paths
        output_tiff_path = os.path.join(PROCESSED_FOLDER, "classified_raster.tif")
        output_png_path = os.path.join(PROCESSED_FOLDER, "classified_raster.png")
        
        # Perform classification
        result = raster_ops.perform_classification(
            raster_path, rules, output_tiff_path, output_png_path
        )
        
        # If download is requested, create a zip file with outputs
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            import tempfile
            import zipfile
            
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip:
                zip_path = tmp_zip.name
                
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                if os.path.exists(output_tiff_path):
                    zipf.write(output_tiff_path, "classified_raster.tif")
                if os.path.exists(output_png_path):
                    zipf.write(output_png_path, "classified_raster.png")
            
            return FileResponse(
                zip_path, 
                filename="raster_classification.zip", 
                media_type="application/zip"
            )
        
        return {"classification_result": result}
    except Exception as e:
        return {"error": f"Error processing raster classification: {str(e)}"}

@router.post("/raster-clipping")
async def raster_clipping(
    raster_file: UploadFile = File(..., description="Raster file to clip"),
    vector_file: UploadFile = File(..., description="Vector boundary file (KML/GeoJSON/Shapefile)"),
    fileDownload: Optional[str] = Query(None)
):
    """Clip a raster using a vector boundary"""
    try:
        # Validate file types
        if not raster_file.filename.lower().endswith(('.tif', '.tiff', '.geotiff')):
            raise ValueError("Invalid raster file type. Please upload a TIFF/GeoTIFF file.")
        
        if not vector_file.filename.lower().endswith(('.kml', '.kmz', '.geojson', '.json', '.shp')):
            raise ValueError("Invalid vector file type. Please upload a KML/GeoJSON/Shapefile.")
        
        # Save uploaded files
        raster_path = os.path.join(PROCESSED_FOLDER, f"input_raster_{raster_file.filename}")
        with open(raster_path, "wb") as f:
            f.write(await raster_file.read())
            
        vector_path = os.path.join(PROCESSED_FOLDER, f"boundary_{vector_file.filename}")
        with open(vector_path, "wb") as f:
            f.write(await vector_file.read())
        
        # Define output paths
        output_tiff_path = os.path.join(PROCESSED_FOLDER, "clipped_raster.tif")
        
        # Perform clipping
        result = raster_ops.perform_raster_clipping(
            raster_path, vector_path, output_tiff_path
        )
        
        # If download is requested, return the clipped file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(output_tiff_path):
                return FileResponse(
                    output_tiff_path, 
                    filename="clipped_raster.tif", 
                    media_type="image/tiff"
                )
            else:
                return {"error": "Clipped raster file not found"}
        
        return {"clipping_result": result}
    except Exception as e:
        return {"error": f"Error processing raster clipping: {str(e)}"}

@router.post("/raster-to-vector")
async def raster_to_vector(
    raster_file: UploadFile = File(..., description="Raster file to convert to vector"),
    fileDownload: Optional[str] = Query(None)
):
    """Convert a raster to vector (Shapefile) format with timeout protection"""
    try:
        # Validate file type
        if not raster_file.filename.lower().endswith(('.tif', '.tiff', '.geotiff')):
            raise ValueError("Invalid file type. Please upload a TIFF/GeoTIFF raster file.")
        
        # Save uploaded raster file
        raster_path = os.path.join(PROCESSED_FOLDER, f"input_raster_{raster_file.filename}")
        with open(raster_path, "wb") as f:
            f.write(await raster_file.read())
        
        # Check file size before processing
        file_size = os.path.getsize(raster_path) / (1024 * 1024)  # Size in MB
        if file_size > 50:  # Limit to 50MB files
            return {"error": f"File too large ({file_size:.1f}MB). Please use files smaller than 50MB or downsample the raster first."}
        
        # Define output paths
        base_name = os.path.splitext(raster_file.filename)[0]
        output_shp_path = os.path.join(PROCESSED_FOLDER, f"vectorized_{base_name}.shp")
        
        # Add timeout protection using asyncio
        import asyncio
        import concurrent.futures
        
        def vectorize_task():
            return raster_ops.perform_raster_to_vector(raster_path, output_shp_path)
        
        # Run with timeout (60 seconds max)
        try:
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(vectorize_task)
                result = future.result(timeout=60)  # 60 second timeout
        except concurrent.futures.TimeoutError:
            return {"error": "Vectorization process timed out after 60 seconds. Please use a smaller raster file or reduce complexity."}
        
        # If download is requested, create ZIP with all shapefile components
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(output_shp_path):
                # Create ZIP file containing all shapefile components
                zip_filename = f"vectorized_{base_name}.zip"
                zip_path = os.path.join(PROCESSED_FOLDER, zip_filename)
                
                # Find all shapefile related files
                shp_base = os.path.splitext(output_shp_path)[0]
                shapefile_extensions = ['.shp', '.shx', '.dbf', '.prj', '.cpg', '.sbn', '.sbx', '.fbn', '.fbx', '.ain', '.aih', '.ixs', '.mxs', '.atx', '.xml']
                
                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    files_added = 0
                    for ext in shapefile_extensions:
                        component_file = shp_base + ext
                        if os.path.exists(component_file):
                            # Add to ZIP with just the filename (no path)
                            zipf.write(component_file, os.path.basename(component_file))
                            files_added += 1
                    
                    if files_added == 0:
                        return {"error": "No shapefile components found to zip"}
                
                return FileResponse(
                    zip_path, 
                    filename=zip_filename, 
                    media_type="application/zip"
                )
            else:
                return {"error": "Vectorized shapefile not found"}
        
        return {"vectorization_result": result}
    except Exception as e:
        return {"error": f"Error processing raster to vector conversion: {str(e)}"}



@router.post("/vector-grid-generation")
async def vector_grid_generation(
    boundary_file: UploadFile = File(..., description="Boundary file (KML or GeoJSON) for grid generation"),
    grid_length: float = Query(..., description="Grid cell length in map units"),
    grid_width: float = Query(..., description="Grid cell width in map units"),
    grid_start_point: str = Query("top", description="Grid start point: 'top', 'bottom', or 'center'"),
    download_grid_points: bool = Query(False, description="Export grid points to Excel"),
    fileDownload: Optional[str] = Query(None)
):
    """Generate polygon and point grids clipped to boundary and save as KML with optional Excel export"""
    try:
        # Validate file type
        if not boundary_file.filename.lower().endswith(('.kml', '.geojson', '.json')):
            raise ValueError("Invalid file type. Please upload a KML or GeoJSON file.")
        
        # Validate grid start point
        if grid_start_point not in ['top', 'bottom', 'center']:
            raise ValueError("Grid start point must be 'top', 'bottom', or 'center'")
        
        # Save the uploaded boundary file
        boundary_path = os.path.join(PROCESSED_FOLDER, f"boundary_{boundary_file.filename}")
        with open(boundary_path, "wb") as f:
            f.write(await boundary_file.read())
        
        # Generate grids
        result = vector_ops.perform_grid(
            boundary_path, 
            grid_length, 
            grid_width, 
            grid_start_point, 
            download_grid_points
        )
        
        # If download is requested, create ZIP with all output files
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            zip_filename = f"grid_generation_{os.path.splitext(boundary_file.filename)[0]}.zip"
            zip_path = os.path.join(PROCESSED_FOLDER, zip_filename)
            
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                # Add polygon grid KML
                if result["polygon_grid_kml_path"] and os.path.exists(result["polygon_grid_kml_path"]):
                    zipf.write(result["polygon_grid_kml_path"], "polygon_grid.kml")
                
                # Add point grid KML
                if result["point_grid_kml_path"] and os.path.exists(result["point_grid_kml_path"]):
                    zipf.write(result["point_grid_kml_path"], "point_grid.kml")
                
                # Add Excel file if generated
                if result["excel_file_path"] and os.path.exists(result["excel_file_path"]):
                    zipf.write(result["excel_file_path"], "grid_points.xlsx")
            
            return FileResponse(
                zip_path, 
                filename=zip_filename, 
                media_type="application/zip"
            )
        
        return {"grid_generation_result": result}
    except Exception as e:
        return {"error": f"Error processing grid generation: {str(e)}"}

@router.post("/vector-extract-gps-points")
async def vector_extract_gps_points(
    input_file: UploadFile = File(..., description="Input vector file (KML or GeoJSON) to extract GPS points from"),
    fileDownload: Optional[str] = Query(None)
):
    """Extract GPS points from vector features and save as KML and Excel files"""
    try:
        # Validate file type
        if not input_file.filename.lower().endswith(('.kml', '.geojson', '.json')):
            raise ValueError("Invalid file type. Please upload a KML or GeoJSON file.")
        
        # Save the uploaded input file
        input_path = os.path.join(PROCESSED_FOLDER, f"input_{input_file.filename}")
        with open(input_path, "wb") as f:
            f.write(await input_file.read())
        
        # Extract GPS points
        kml_path, excel_path = vector_ops.perform_extract_gps_points(input_path)
        
        # If download is requested, create ZIP with both output files
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            zip_filename = f"gps_points_{os.path.splitext(input_file.filename)[0]}.zip"
            zip_path = os.path.join(PROCESSED_FOLDER, zip_filename)
            
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                # Add KML file
                if os.path.exists(kml_path):
                    zipf.write(kml_path, os.path.basename(kml_path))
                
                # Add Excel file
                if os.path.exists(excel_path):
                    zipf.write(excel_path, os.path.basename(excel_path))
            
            return FileResponse(
                zip_path, 
                filename=zip_filename, 
                media_type="application/zip"
            )
        
        return {
            "gps_extraction_result": {
                "kml_path": kml_path,
                "excel_path": excel_path,
                "message": "GPS points extracted successfully"
            }
        }
    except Exception as e:
        return {"error": f"Error extracting GPS points: {str(e)}"}