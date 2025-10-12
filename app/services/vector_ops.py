
import geopandas as gpd
import fiona
import tempfile
import os
import logging
from io import BytesIO
from shapely.geometry import mapping

def kml2shp(kml_path: str) -> str:
    """
    Converts a KML file (by path) to a zipped Shapefile and returns the zip file path.
    """
    import zipfile

    # Read KML into GeoDataFrame
    gdf = gpd.read_file(kml_path, driver='KML')

    # Always reproject to EPSG:4326
    if gdf.crs is None or gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)

    # Write to Shapefile
    shp_dir = tempfile.mkdtemp()
    shp_path = os.path.join(shp_dir, 'output.shp')
    gdf.to_file(shp_path, driver='ESRI Shapefile')

    # Zip all shapefile components
    zip_path = os.path.join(shp_dir, 'output_shapefile.zip')
    with zipfile.ZipFile(zip_path, 'w') as zipf:
        for ext in ['shp', 'shx', 'dbf', 'prj', 'cpg']:
            f = os.path.join(shp_dir, f'output.{ext}')
            if os.path.exists(f):
                zipf.write(f, arcname=f'output.{ext}')
    return zip_path

def convert_kml_to_shapefile(file_bytes: bytes, mode=None, fileDownload: str = None):
    import tempfile
    import os
    import geopandas as gpd
    import logging

    try:
        # Write KML to a temporary file
        with tempfile.NamedTemporaryFile(suffix='.kml', delete=False) as tmp:
            tmp.write(file_bytes)
            tmp.flush()
            tmp_path = tmp.name

        # If fileDownload is YES, return zipped Shapefile as file download
        if fileDownload and fileDownload.upper() == 'YES':
            from fastapi.responses import FileResponse
            zip_path = kml2shp(tmp_path)
            os.unlink(tmp_path)
            return FileResponse(zip_path, filename='output_shapefile.zip', media_type='application/zip')

        # Otherwise, return GeoJSON
        gdf = gpd.read_file(tmp_path, driver='KML')
        if gdf.crs is None or gdf.crs.to_epsg() != 4326:
            gdf = gdf.to_crs(epsg=4326)
        geojson = gdf.to_json()
        os.unlink(tmp_path)
        return {"status": "ok", "geojson": geojson}
    except Exception as e:
        logging.exception("KML to Shapefile conversion failed")
        if mode == 'DEV':
            return {"status": "error", "detail": str(e)}
        return {"status": "error", "detail": "Failed to convert KML to GeoJSON."}
    
def convert_shapefile_to_kml(file_bytes: bytes, mode=None):
    # TODO: parse Shapefile from memory and return as KML
    return {"status": "ok", "kml": {}}

def point_kml_to_line_kml(file_bytes: bytes, mode=None, fileDownload: str = None):

    try:
        # Write KML to a temporary file
        with tempfile.NamedTemporaryFile(suffix='.kml', delete=False) as tmp:
            tmp.write(file_bytes)
            tmp.flush()
            tmp_path = tmp.name

        # Read KML into GeoDataFrame
        gdf = gpd.read_file(tmp_path, driver='KML')
        os.unlink(tmp_path)

        # Filter only Point geometries
        points_gdf = gdf[gdf.geometry.type == 'Point']

        if points_gdf.empty or len(points_gdf) < 2:
            return {"status": "error", "detail": "At least two points are required to form a line."}

        # Sort points by their order in the file (index)
        points_gdf = points_gdf.reset_index(drop=True)
        coords = [(pt.x, pt.y) for pt in points_gdf.geometry]

        # Create LineString
        line = LineString(coords)
        line_gdf = gpd.GeoDataFrame({'name': ['Line from Points'], 'geometry': [line]}, crs='EPSG:4326')

        # If fileDownload is YES, return as KML file
        if fileDownload and fileDownload.upper() == 'YES':
            from fastapi.responses import FileResponse
            out_dir = tempfile.mkdtemp()
            out_kml = os.path.join(out_dir, 'line.kml')
            line_gdf.to_file(out_kml, driver='KML')
            # DO NOT delete out_kml here; let FastAPI serve it
            return FileResponse(out_kml, filename='line.kml', media_type='application/vnd.google-earth.kml+xml')

        # Otherwise, return as GeoJSON and KML string
        geojson = line_gdf.to_json()
        with tempfile.NamedTemporaryFile(suffix='.kml', delete=False) as tmp_kml:
            line_gdf.to_file(tmp_kml.name, driver='KML')
            tmp_kml.flush()
            tmp_kml.seek(0)
            kml_string = tmp_kml.read().decode('utf-8')
            os.unlink(tmp_kml.name)

        return {"status": "ok", "geojson": geojson, "kml": kml_string}

    except Exception as e:
        logging.exception("Point KML to Line KML conversion failed")
        if mode == 'DEV':
            return {"status": "error", "detail": str(e)}
        return {"status": "error", "detail": "Failed to convert Point KML to Line KML."}

def line_kml_to_polygon_kml(file_bytes: bytes, mode=None):
    # TODO: convert line KML to polygon KML
    return {"status": "ok", "kml": {}}


# --- New functions for merging KMLs ---
import xml.etree.ElementTree as ET
from fastapi import HTTPException

def validate_kml(file_bytes: bytes):
    """
    Validates if the provided bytes are a valid KML file with at least one geometry.
    Raises Exception if invalid.
    """
    try:
        tree = ET.ElementTree(ET.fromstring(file_bytes.decode('utf-8')))
        root = tree.getroot()
        # KML namespace handling
        ns = {'kml': 'http://www.opengis.net/kml/2.2'}
        placemarks = root.findall('.//kml:Placemark', ns)
        if not placemarks:
            raise Exception("No Placemark found in KML.")
        # Check for at least one geometry
        has_geom = False
        for pm in placemarks:
            if pm.find('.//kml:Point', ns) is not None or \
               pm.find('.//kml:LineString', ns) is not None or \
               pm.find('.//kml:Polygon', ns) is not None:
                has_geom = True
                break
        if not has_geom:
            raise Exception("No geometry found in KML.")
    except Exception as e:
        raise Exception(f"Invalid KML: {str(e)}")


def merge_kml_files(list_of_kml_bytes):
    """
    Merges multiple KML files into a single GeoJSON and KML string.
    Returns (geojson_dict, kml_string)
    """
    import geopandas as gpd
    import tempfile
    import os
    import fiona
    import pandas as pd
    from fastapi.encoders import jsonable_encoder

    gdfs = []
    temp_files = []
    for kml_bytes in list_of_kml_bytes:
        tmp = tempfile.NamedTemporaryFile(suffix='.kml', delete=False)
        tmp.write(kml_bytes)
        tmp.flush()
        tmp_path = tmp.name
        temp_files.append(tmp_path)
        try:
            gdf = gpd.read_file(tmp_path, driver='KML')
            gdfs.append(gdf)
        except Exception as e:
            for f in temp_files:
                os.unlink(f)
            raise Exception(f"Error reading KML: {e}")

    # Merge all GeoDataFrames
    merged_gdf = pd.concat(gdfs, ignore_index=True)
    merged_gdf = gpd.GeoDataFrame(merged_gdf, geometry='geometry')
    merged_gdf.crs = 'EPSG:4326'

    # GeoJSON output
    geojson = jsonable_encoder(merged_gdf.__geo_interface__)

    # KML output
    kml_tmp_dir = tempfile.mkdtemp()
    kml_path = os.path.join(kml_tmp_dir, 'merged.kml')
    merged_gdf.to_file(kml_path, driver='KML')
    with open(kml_path, 'r', encoding='utf-8') as f:
        kml_string = f.read()

    # Cleanup
    for f in temp_files:
        os.unlink(f)
    try:
        os.unlink(kml_path)
        os.rmdir(kml_tmp_dir)
    except Exception:
        pass

    return geojson, kml_string
