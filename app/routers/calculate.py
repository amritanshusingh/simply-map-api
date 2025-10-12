from fastapi import APIRouter, UploadFile, File, Query
from fastapi.responses import FileResponse
from app.services import calculate_ops
from app.services.hydrological_operations import HydrologicalOperations
from app.services.forestry_tools import ForestryTools
from app.services.terrain_analysis import TerrainAnalysis
from app.services.raster_processing import RasterProcessing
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

@router.post("/difference")
async def calculate_difference(file1: UploadFile = File(...), file2: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_difference(await file1.read(), await file2.read(), mode)

@router.post("/addition")
async def calculate_addition(file1: UploadFile = File(...), file2: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_addition(await file1.read(), await file2.read(), mode)

@router.post("/union")
async def calculate_union(file1: UploadFile = File(...), file2: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_union(await file1.read(), await file2.read(), mode)

@router.post("/intersection")
async def calculate_intersection(file1: UploadFile = File(...), file2: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_intersection(await file1.read(), await file2.read(), mode)

@router.post("/slope")
async def calculate_slope(file: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_slope(await file.read(), mode)

@router.post("/aspect")
async def calculate_aspect(file: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_aspect(await file.read(), mode)

@router.post("/hillshade")
async def calculate_hillshade(file: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_hillshade(await file.read(), mode)

@router.post("/ruggedness")
async def calculate_ruggedness(file: UploadFile = File(...), mode: Optional[str] = Query(None)):
    return await calculate_ops.calculate_ruggedness(await file.read(), mode)

# ===== NEW CALCULATION ENDPOINTS MOVED FROM GENERATE.PY =====

@router.post("/evi")
async def calculate_evi(
    file: UploadFile = File(...),
    red_band: int = Query(3, description="Red band number"),
    blue_band: int = Query(1, description="Blue band number"),
    nir_band: int = Query(4, description="Near-infrared band number"),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate Enhanced Vegetation Index (EVI) from uploaded raster file"""
    try:
        # Validate file type - accept raster files
        if not file.filename.lower().endswith(('.tif', '.tiff', '.geotiff')):
            raise ValueError("Invalid file type. Please upload a raster file (.tif, .tiff, .geotiff) for EVI calculation.")
        
        # Save uploaded raster file to temporary location
        with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp:
            tmp.write(await file.read())
            tmp.flush()
            raster_path = tmp.name
        
        try:
            # Calculate EVI directly from the raster file
            evi_tiff, evi_png, bounds = forestry_ops.get_evi(raster_path, red_band, blue_band, nir_band)
            
            # If download is requested, create a zip file with both outputs
            if fileDownload and fileDownload.lower() in ["true", "yes"]:
                with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip_file:
                    zip_path = tmp_zip_file.name
                    
                with zipfile.ZipFile(zip_path, 'w') as zipf:
                    if os.path.exists(evi_tiff):
                        zipf.write(evi_tiff, "evi_result.tif")
                    if os.path.exists(evi_png):
                        zipf.write(evi_png, "evi_result.png")
                
                return FileResponse(
                    zip_path, 
                    filename="evi.zip", 
                    media_type="application/zip"
                )
            
            return {"evi_tiff": evi_tiff, "evi_png": evi_png, "bounds": bounds}
        finally:
            if os.path.exists(raster_path):
                os.unlink(raster_path)
                
    except Exception as e:
        return {"error": f"Error processing EVI: {str(e)}"}

@router.post("/ndvi")
async def calculate_ndvi(
    file: UploadFile = File(...),
    red_band: int = Query(3, description="Red band number"),
    nir_band: int = Query(4, description="Near-infrared band number"),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate Normalized Difference Vegetation Index (NDVI) from uploaded raster file"""
    try:
        # Validate file type - accept raster files
        if not file.filename.lower().endswith(('.tif', '.tiff', '.geotiff')):
            raise ValueError("Invalid file type. Please upload a raster file (.tif, .tiff, .geotiff) for NDVI calculation.")
        
        # Save uploaded raster file to temporary location
        with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp:
            tmp.write(await file.read())
            tmp.flush()
            raster_path = tmp.name
        
        try:
            # Calculate NDVI directly from the raster file
            ndvi_tiff, ndvi_png, bounds = forestry_ops.get_ndvi(raster_path, red_band, nir_band)
            
            # If download is requested, create a zip file with both outputs
            if fileDownload and fileDownload.lower() in ["true", "yes"]:
                with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip_file:
                    zip_path = tmp_zip_file.name
                    
                with zipfile.ZipFile(zip_path, 'w') as zipf:
                    if os.path.exists(ndvi_tiff):
                        zipf.write(ndvi_tiff, "ndvi_result.tif")
                    if os.path.exists(ndvi_png):
                        zipf.write(ndvi_png, "ndvi_result.png")
                
                return FileResponse(
                    zip_path, 
                    filename="ndvi.zip", 
                    media_type="application/zip"
                )
            
            return {"ndvi_tiff": ndvi_tiff, "ndvi_png": ndvi_png, "bounds": bounds}
        finally:
            if os.path.exists(raster_path):
                os.unlink(raster_path)
                
    except Exception as e:
        return {"error": f"Error processing NDVI: {str(e)}"}

@router.post("/waterbody-suitability")
async def waterbody_suitability(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate waterbody suitability from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_waterbody.tif")
        result = forestry_ops.get_waterbody_suitability_raster(boundary_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="waterbody_suitability.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"waterbody_suitability_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing waterbody suitability: {str(e)}"}

@router.post("/best-watchtower-sites")
async def best_watchtower_sites(
    file: UploadFile = File(...),
    max_candidates: int = Query(50000, description="Maximum number of candidate sites"),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Find best watchtower sites from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_watchtower.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "best_watchtower_sites.tif")
        result = forestry_ops.get_best_watchtower_sites(dem_path, output_path, max_candidates)
        
        # If download is requested, return the raster file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="best_watchtower_sites.tif", 
                    media_type="image/tiff"
                )
            else:
                return {"error": "Output raster file not found"}
        
        return {"watchtower_sites_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing watchtower sites: {str(e)}"}

@router.post("/terrain-slope")
async def terrain_slope(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate slope from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_slope.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "slope.tif")
        result = terrain_ops.get_slope(boundary_path, output_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="slope.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"slope_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing terrain slope: {str(e)}"}

@router.post("/terrain-aspect")
async def terrain_aspect(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate aspect from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_aspect.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "aspect.tif")
        result = terrain_ops.get_aspect(boundary_path, output_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="aspect.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"aspect_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing terrain aspect: {str(e)}"}

@router.post("/terrain-hillshade")
async def terrain_hillshade(
    file: UploadFile = File(...),
    azimuth: float = Query(315.0, description="Azimuth angle"),
    altitude: float = Query(45.0, description="Altitude angle"),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate hillshade from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_hillshade.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "hillshade.tif")
        result = terrain_ops.get_hillshade(boundary_path, output_path, azimuth, altitude)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="hillshade.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"hillshade_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing terrain hillshade: {str(e)}"}

@router.post("/terrain-ruggedness")
async def terrain_ruggedness(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate terrain ruggedness from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_ruggedness.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "ruggedness.tif")
        result = terrain_ops.get_ruggedness(boundary_path, output_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="ruggedness.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"ruggedness_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing terrain ruggedness: {str(e)}"}

@router.post("/terrain-landform-classification")
async def terrain_landform_classification(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate landform classification from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_landform.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "landform_classification.tif")
        result = terrain_ops.get_landform_classification(boundary_path, output_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="landform_classification.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"landform_classification_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing landform classification: {str(e)}"}

@router.post("/terrain-solar-radiation")
async def terrain_solar_radiation(
    file: UploadFile = File(...),
    mode: Optional[str] = Query(None),
    fileDownload: Optional[str] = Query(None)
):
    """Calculate solar radiation index from KML boundary"""
    try:
        dem_path, boundary_path = await process_kml_to_dem(file, "extracted_dem_solar.tif")
        output_path = os.path.join(PROCESSED_FOLDER, "solar_radiation.tif")
        result = terrain_ops.get_solar_radiation_index(boundary_path, output_path)
        
        # If download is requested, return the file
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            if os.path.exists(result):
                return FileResponse(
                    result, 
                    filename="solar_radiation.tif", 
                    media_type="application/octet-stream"
                )
            else:
                return {"error": "Output file not found"}
        
        return {"solar_radiation_path": result, "boundary_path": boundary_path}
    except Exception as e:
        return {"error": f"Error processing solar radiation: {str(e)}"}

@router.post("/raster-algebra")
async def raster_algebra(
    raster_files: List[UploadFile] = File(..., description="List of raster files for algebra operations"),
    expression: str = Query(..., description="Mathematical expression (e.g., 'raster1 + raster2', 'raster1 * 0.5 + raster2 * 0.3')"),
    fileDownload: Optional[str] = Query(None)
):
    """Perform raster algebra operations using mathematical expressions"""
    try:
        # Validate that we have at least one raster file
        if not raster_files:
            raise ValueError("At least one raster file is required.")
        
        # Validate file types and save uploaded files
        raster_paths = []
        for i, raster_file in enumerate(raster_files):
            if not raster_file.filename.lower().endswith(('.tif', '.tiff', '.geotiff')):
                raise ValueError(f"Invalid file type for {raster_file.filename}. Please upload TIFF/GeoTIFF files.")
            
            raster_path = os.path.join(PROCESSED_FOLDER, f"input_raster_{i+1}_{raster_file.filename}")
            with open(raster_path, "wb") as f:
                f.write(await raster_file.read())
            raster_paths.append(raster_path)
        
        # Define output paths
        output_tiff_path = os.path.join(PROCESSED_FOLDER, "algebra_result.tif")
        output_png_path = os.path.join(PROCESSED_FOLDER, "algebra_result.png")
        
        # Perform raster algebra
        result = raster_ops.perform_raster_algebra(
            raster_paths, expression, output_tiff_path, output_png_path
        )
        
        # If download is requested, create a zip file with outputs
        if fileDownload and fileDownload.lower() in ["true", "yes"]:
            import tempfile
            import zipfile
            
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_zip:
                zip_path = tmp_zip.name
                
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                if os.path.exists(output_tiff_path):
                    zipf.write(output_tiff_path, "algebra_result.tif")
                if os.path.exists(output_png_path):
                    zipf.write(output_png_path, "algebra_result.png")
            
            return FileResponse(
                zip_path, 
                filename="raster_algebra.zip", 
                media_type="application/zip"
            )
        
        return {"algebra_result": result}
    except Exception as e:
        return {"error": f"Error processing raster algebra: {str(e)}"}
