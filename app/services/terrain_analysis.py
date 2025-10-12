import os
import subprocess
import rasterio
import numpy as np
from app.services.utils import Utils
import sys
import pandas as pd
import geopandas as gpd
import json
from rasterio.transform import Affine
from rasterio.mask import mask
from rasterstats import zonal_stats
import base64
import os
import json
import geopandas as gpd
import rasterio
from rasterio.mask import mask
from shapely.geometry import LineString, Polygon, MultiLineString, MultiPolygon


import numpy as np
import matplotlib.pyplot as plt
from app.services.hydrological_operations import HydrologicalOperations
from PIL import Image

class TerrainAnalysis:
    
    def __init__(self, processed_folder, uploads_folder):
        self.processed_folder = processed_folder
        self.uploads_folder = uploads_folder
        self.utils = Utils(processed_folder)
        self.hydro_ops = HydrologicalOperations(processed_folder)
        
        # Configure GDAL environment for compatibility
        os.environ['GDAL_DISABLE_READDIR_ON_OPEN'] = 'EMPTY_DIR'
        os.environ['GDAL_MAX_DATASET_POOL_SIZE'] = '512'
        os.environ['GDAL_DATA'] = '/usr/share/gdal'
        os.environ['CPL_VSIL_CURL_ALLOWED_EXTENSIONS'] = '.tif,.tiff,.vrt,.ovr'
        os.environ['GDAL_CACHEMAX'] = '512'


    def get_contours(self, boundary_layer_path, contour_interval, output_shp_path, output_kml_path, dem_type='srtm'):
        """
        Generate contour lines from a DEM, save as shapefile and KML.
        """
        # Step 1: Prepare paths
        dem_tiff_path = os.path.join(self.processed_folder, f"dem_{os.path.splitext(os.path.basename(boundary_layer_path))[0]}.tif")
        clipped_tiff_path = os.path.join(self.processed_folder, f"clipped_dem_{os.path.splitext(os.path.basename(boundary_layer_path))[0]}.tif")

        # Step 2: Extract DEM if not exists
        if not os.path.exists(dem_tiff_path):
            self.utils.extract_dem(boundary_layer_path, dem_tiff_path, dem_type)

        # Step 3: Clip DEM to boundary
        boundary_gdf = gpd.read_file(boundary_layer_path)
        if boundary_gdf.crs is None:
            raise ValueError("Boundary layer does not have a defined CRS.")
        boundary_gdf = boundary_gdf.to_crs(epsg=4326)
        boundary_geojson = [json.loads(boundary_gdf.to_json())['features'][0]['geometry']]

        with rasterio.open(dem_tiff_path) as src:
            out_image, out_transform = mask(src, boundary_geojson, crop=True)
            out_meta = src.meta.copy()
            out_meta.update({
                "driver": "GTiff",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform
            })
            with rasterio.open(clipped_tiff_path, "w", **out_meta) as dest:
                dest.write(out_image)

        # Step 4: Generate contours using matplotlib
        with rasterio.open(clipped_tiff_path) as src:
            elevation = src.read(1)
            transform = src.transform
            elevation = np.ma.masked_equal(elevation, src.nodata)
            max_elevation = elevation.max()
            levels = np.arange(0, max_elevation + int(contour_interval), int(contour_interval))
            fig, ax = plt.subplots()
            contour_set = ax.contour(elevation, levels=levels)
            plt.close(fig)

        # Step 5: Convert contours to GeoDataFrame using allsegs
        contours = []
        heights = []
        
        # Use allsegs to extract contour line segments
        for i, level in enumerate(levels):
            try:
                if i < len(contour_set.allsegs):
                    segments = contour_set.allsegs[i]
                    
                    for segment in segments:
                        if len(segment) > 1:
                            # Transform coordinates from array indices to geographic coordinates
                            line_coords = []
                            for x, y in segment:
                                # Apply the transformation to convert array coordinates to geographic
                                geo_x, geo_y = transform * (x, y)
                                line_coords.append((geo_x, geo_y))
                            
                            if len(line_coords) > 1:
                                # Create LineString geometry
                                line = LineString(line_coords)
                                contours.append(line)
                                heights.append(level)
                                
            except (IndexError, AttributeError, ValueError) as e:
                print(f"Skipping contour level {level} due to error: {e}")
                continue

        contour_gdf = gpd.GeoDataFrame({'geometry': contours, 'height': heights}, crs="EPSG:4326")
        contour_gdf.to_file(output_shp_path, driver="ESRI Shapefile")
        contour_gdf.to_file(output_kml_path, driver="KML")

        # Step 6: Clean up
        if os.path.exists(clipped_tiff_path):
            os.remove(clipped_tiff_path)
        if os.path.exists(dem_tiff_path):
            os.remove(dem_tiff_path)

        return output_shp_path, output_kml_path

    def get_slope(self, boundary_layer_path, output_path):
        print("Calculating Slope using GDAL...")
        dem_path = os.path.join(self.processed_folder, "extracted_dem1.tif")
        reproj_dem_path = os.path.join(self.processed_folder, "rep_dem.tif")
        reproj_slope_path = os.path.join(self.processed_folder, "rep_slope.tif")
        target_crs = "EPSG:32643"

        self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")
        

        #convert Filled DEM to projected coordinate system
        self.utils.reproject_raster(dem_path, reproj_dem_path, "EPSG:32643" )
        
        # Run GDAL Command
        subprocess.run(["gdaldem", "slope", reproj_dem_path, reproj_slope_path, "-compute_edges"], check=True)

        
        # Handle NoData values
        self.utils.handle_nodata(reproj_slope_path)

        #convert Slope geographic coordinate system
        self.utils.reproject_raster(reproj_slope_path, output_path, "EPSG:4326" )
        os.remove(dem_path)
        os.remove(reproj_dem_path)
        os.remove(reproj_slope_path)
        
        return output_path


    def get_aspect(self, boundary_layer_path, output_path):
        """
        Generate aspect raster from DEM.
        """
        print("Generating aspect raster...")
        dem_path = os.path.join(self.processed_folder, "extracted_dem.tif")
        self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")

        # Generate aspect using GDAL
        subprocess.run(["gdaldem", "aspect", dem_path, output_path, "-compute_edges"], check=True)

        # Delete intermediate files
        os.remove(dem_path)

        print(f"Aspect raster saved to: {output_path}")
        return output_path

    def get_aspect_from_dem(self,dem_path,output_path):
        """
        Generate aspect raster from DEM.
        """
        print("Generating aspect raster...")
        
        # Generate aspect using GDAL
        subprocess.run(["gdaldem", "aspect", dem_path, output_path, "-compute_edges"], check=True)

        # Delete intermediate files
        
        print(f"Aspect raster saved to: {output_path}")
        return output_path



    def get_hillshade(self, boundary_layer_path, output_path, azimuth=315, altitude=45):
        """
        Generate hillshade raster from DEM.
        """
        print("Generating hillshade raster...")
        dem_path = os.path.join(self.processed_folder, "extracted_dem.tif")
        self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")

        # Generate hillshade using GDAL
        subprocess.run(["gdaldem", "hillshade", dem_path, output_path,
                       "-az", str(azimuth), "-alt", str(altitude), "-compute_edges"], check=True)

        # Delete intermediate files
        os.remove(dem_path)

        print(f"Hillshade raster saved to: {output_path}")
        return output_path

    def get_ruggedness(self, boundary_layer_path, output_path):
        """
        Calculate ruggedness index from DEM.
        """
        print("Calculating ruggedness index...")
        dem_path = os.path.join(self.processed_folder, "extracted_dem.tif")
        self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")

        # Generate ruggedness using GDAL (terrain ruggedness index)
        subprocess.run(["gdaldem", "TRI", dem_path, output_path, "-compute_edges"], check=True)

        # Delete intermediate files
        os.remove(dem_path)

        print(f"Ruggedness raster saved to: {output_path}")
        return output_path

    def get_ruggedness_from_dem(self, dem_path):
        print("Calculating Ruggedness using GDAL...")
        output_path = os.path.join(self.processed_folder, "dem_ruggedness.tif")
   

        # Generate ruggedness using GDAL (terrain ruggedness index)
        subprocess.run(["gdaldem", "TRI", dem_path, output_path, "-compute_edges"], check=True)
        
        print(f"Ruggedness raster saved to: {output_path}")
        return output_path

    def get_elevation_profile(self, boundary_layer_path, output_path):
        """
        If boundary is a line: sample DEM along the line (in meters), save CSV and PNG chart.
        If boundary is a polygon: clip DEM to polygon and save raster.
        """
        print("Generating elevation profile...")
        dem_path = os.path.join(self.processed_folder, "extracted_dem.tif")
        self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")

        boundary_gdf = gpd.read_file(boundary_layer_path)
        if boundary_gdf.crs is None:
            raise ValueError("Boundary layer does not have a defined CRS.")

        geom = boundary_gdf.geometry.iloc[0]
        
        # Handle GeometryCollection by extracting the first geometry
        if hasattr(geom, 'geoms') and len(geom.geoms) > 0:
            geom = geom.geoms[0]
            print(f"Extracted geometry type from collection: {geom.geom_type}")

        # If the geometry is a LineString or MultiLineString, do profile
        if isinstance(geom, (LineString, MultiLineString)):
            # Reproject to UTM for accurate distance in meters
            utm_crs = boundary_gdf.estimate_utm_crs()
            boundary_gdf_proj = boundary_gdf.to_crs(utm_crs)
            geom_proj = boundary_gdf_proj.geometry.iloc[0]
            if isinstance(geom_proj, MultiLineString):
                line = list(geom_proj.geoms)[0]
            else:
                line = geom_proj

            num_points = 100  # You can make this configurable
            distances = np.linspace(0, line.length, num_points)
            points = [line.interpolate(distance) for distance in distances]

            # Transform points back to WGS84 for DEM sampling
            points_gdf = gpd.GeoDataFrame(geometry=points, crs=utm_crs).to_crs("EPSG:4326")
            lons = points_gdf.geometry.x.values
            lats = points_gdf.geometry.y.values

            # Sample DEM at each point
            with rasterio.open(dem_path) as src:
                elevations = []
                for lon, lat in zip(lons, lats):
                    try:
                        row, col = src.index(lon, lat)
                        elev = src.read(1)[row, col]
                    except IndexError:
                        elev = np.nan
                    elevations.append(elev)

            # Save as CSV
            profile_csv_path = output_path + "_profile.csv"
            df = pd.DataFrame({
                "distance_m": distances,
                "elevation": elevations
            })
            df.to_csv(profile_csv_path, index=False)
            print(f"Elevation profile CSV saved to: {profile_csv_path}")

            # Generate PNG chart
            profile_png_path = output_path + "_profile.png"
            plt.figure(figsize=(10, 4))
            plt.plot(distances, elevations, marker='o', linewidth=2)
            plt.xlabel("Distance (meters)")
            plt.ylabel("Elevation (meters)")
            plt.title("Elevation Profile")
            plt.grid(True)
            plt.tight_layout()
            plt.savefig(profile_png_path)
            plt.close()
            print(f"Elevation profile chart saved to: {profile_png_path}")

            return {
                "csv_path": profile_csv_path,
                "png_path": profile_png_path
            }

        # If the geometry is a Polygon or MultiPolygon, clip DEM to polygon and save raster
        elif isinstance(geom, (Polygon, MultiPolygon)):
            print("Clipping DEM to polygon area")
            
            # Clip the DEM to the polygon boundary
            clipped_raster_path = output_path + "_clipped.tif"
            
            with rasterio.open(dem_path) as src:
                # Mask the raster with the polygon
                out_image, out_transform = mask(src, [geom], crop=True)
                out_meta = src.meta.copy()
                
                # Update metadata for the clipped raster
                out_meta.update({
                    "driver": "GTiff",
                    "height": out_image.shape[1],
                    "width": out_image.shape[2], 
                    "transform": out_transform
                })
                
                # Write the clipped raster
                with rasterio.open(clipped_raster_path, "w", **out_meta) as dest:
                    dest.write(out_image)
            
            print(f"Clipped DEM raster saved to: {clipped_raster_path}")
            
            return {
                "raster_path": clipped_raster_path
            }

        else:
            raise ValueError("Boundary geometry must be a LineString or MultiLineString for elevation profile.")


        
    def get_landform_classification(self, boundary_layer_path, output_path):
        """
        Perform landform classification based on DEM using slope and curvature.
        """
        print("Performing landform classification...")

        dem_path = os.path.join(self.processed_folder, "extracted_dem.tif")
        self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")

        # Generate slope using simple GDAL approach
        slope_path = os.path.join(self.processed_folder, "dem_slope.tif")
        reproj_dem_path = os.path.join(self.processed_folder, "rep_dem_slope.tif")
        reproj_slope_path = os.path.join(self.processed_folder, "rep_slope.tif")
        
        # Reproject DEM to projected coordinate system for slope calculation
        self.utils.reproject_raster(dem_path, reproj_dem_path, "EPSG:32643")
        
        # Run simple GDAL slope command
        subprocess.run(["gdaldem", "slope", reproj_dem_path, reproj_slope_path, "-compute_edges"], check=True)
        
        # Handle NoData values and reproject back to geographic
        self.utils.handle_nodata(reproj_slope_path)
        self.utils.reproject_raster(reproj_slope_path, slope_path, "EPSG:4326")
        
        # Clean up temporary files
        if os.path.exists(reproj_dem_path):
            os.remove(reproj_dem_path)
        if os.path.exists(reproj_slope_path):
            os.remove(reproj_slope_path)
            
        # Generate curvature rasters
        curvature_paths = self.hydro_ops.get_curvature(dem_path)
        # Assume get_curvature returns a dict with keys 'profile_curvature_path' and 'plan_curvature_path'
        curvature_path = curvature_paths["profile_curvature_path"]

        # Now, classify using rules (example: use slope and profile curvature)
        # We'll use the following logic:
        # 1: Flat             (slope < 2)
        # 2: Slope            (slope >= 2 & abs(curv) < 0.005)
        # 3: Convex Slope     (slope >= 2 & curv > 0.005)
        # 4: Concave Slope    (slope >= 2 & curv < -0.005)
        # 5: Ridge            (slope < 2 & curv > 0.005)
        # 6: Peak             (slope < 2 & curv > 0.02)
        # 7: Channel          (slope < 2 & curv < -0.005)
        # 8: Pit              (slope < 2 & curv < -0.02)

        # We'll do this in Python and write the classified raster
        import rasterio
        import numpy as np

        try:
            with rasterio.open(slope_path) as slope_src, rasterio.open(curvature_path) as curv_src:
                slope = slope_src.read(1)
                curv = curv_src.read(1)
                profile = slope_src.profile
                classified = np.zeros_like(slope, dtype=np.uint8)

                # 1: Flat
                classified[(slope < 2)] = 1
                # 2: Slope
                classified[(slope >= 2) & (np.abs(curv) < 0.005)] = 2
                # 3: Convex Slope
                classified[(slope >= 2) & (curv > 0.005)] = 3
                # 4: Concave Slope
                classified[(slope >= 2) & (curv < -0.005)] = 4
                # 5: Ridge
                classified[(slope < 2) & (curv > 0.005)] = 5
                # 6: Peak
                classified[(slope < 2) & (curv > 0.02)] = 6
                # 7: Channel
                classified[(slope < 2) & (curv < -0.005)] = 7
                # 8: Pit
                classified[(slope < 2) & (curv < -0.02)] = 8

                # Save the classified raster
                profile.update(dtype=rasterio.uint8, count=1)
                with rasterio.open(output_path, 'w', **profile) as dst:
                    dst.write(classified, 1)
        except Exception as e:
            print(f"Error in landform classification: {e}")
            # Fallback: create a simple classification based on slope only
            with rasterio.open(slope_path) as slope_src:
                slope = slope_src.read(1)
                profile = slope_src.profile
                classified = np.zeros_like(slope, dtype=np.uint8)
                classified[slope < 2] = 1  # Flat
                classified[slope >= 2] = 2  # Slope
                
                profile.update(dtype=rasterio.uint8, count=1)
                with rasterio.open(output_path, 'w', **profile) as dst:
                    dst.write(classified, 1)

        # Clean up intermediate files if desired
        if os.path.exists(dem_path):
            os.remove(dem_path)
        if os.path.exists(slope_path):
            os.remove(slope_path)
        if os.path.exists(curvature_path):
            os.remove(curvature_path)

        print(f"Landform classification raster saved to: {output_path}")
        return output_path

    def get_landform_classification_from_dem(self, dem_path, output_path):
        """
        Perform landform classification based on DEM using slope and curvature.
        """
        print("Performing landform classification...")

        
        # Generate slope using simple GDAL approach
        slope_path = os.path.join(self.processed_folder, "dem_slope.tif")
        reproj_dem_path = os.path.join(self.processed_folder, "rep_dem_slope.tif")
        reproj_slope_path = os.path.join(self.processed_folder, "rep_slope.tif")
        
        # Reproject DEM to projected coordinate system for slope calculation
        self.utils.reproject_raster(dem_path, reproj_dem_path, "EPSG:32643")
        
        # Run simple GDAL slope command
        subprocess.run(["gdaldem", "slope", reproj_dem_path, reproj_slope_path, "-compute_edges"], check=True)
        
        # Handle NoData values and reproject back to geographic
        self.utils.handle_nodata(reproj_slope_path)
        self.utils.reproject_raster(reproj_slope_path, slope_path, "EPSG:4326")
        
        # Clean up temporary files
        if os.path.exists(reproj_dem_path):
            os.remove(reproj_dem_path)
        if os.path.exists(reproj_slope_path):
            os.remove(reproj_slope_path)
            
        # Generate curvature rasters
        curvature_paths = self.hydro_ops.get_curvature(dem_path)
        # Assume get_curvature returns a dict with keys 'profile_curvature_path' and 'plan_curvature_path'
        curvature_path = curvature_paths["profile_curvature_path"]

        # Align rasters if needed (optional, if not already aligned)
        self.utils.align_raster(slope_path, dem_path)
        self.utils.align_raster(curvature_path, dem_path)

        # Now, classify using rules (example: use slope and profile curvature)
        # We'll use the following logic:
        # 1: Flat             (slope < 2)
        # 2: Slope            (slope >= 2 & abs(curv) < 0.005)
        # 3: Convex Slope     (slope >= 2 & curv > 0.005)
        # 4: Concave Slope    (slope >= 2 & curv < -0.005)
        # 5: Ridge            (slope < 2 & curv > 0.005)
        # 6: Peak             (slope < 2 & curv > 0.02)
        # 7: Channel          (slope < 2 & curv < -0.005)
        # 8: Pit              (slope < 2 & curv < -0.02)

        # We'll do this in Python and write the classified raster
        import rasterio
        import numpy as np

        with rasterio.open(slope_path) as slope_src, rasterio.open(curvature_path) as curv_src:
            slope = slope_src.read(1)
            curv = curv_src.read(1)
            profile = slope_src.profile
            classified = np.zeros_like(slope, dtype=np.uint8)

            # 1: Flat
            classified[(slope < 2)] = 1
            # 2: Slope
            classified[(slope >= 2) & (np.abs(curv) < 0.005)] = 2
            # 3: Convex Slope
            classified[(slope >= 2) & (curv > 0.005)] = 3
            # 4: Concave Slope
            classified[(slope >= 2) & (curv < -0.005)] = 4
            # 5: Ridge
            classified[(slope < 2) & (curv > 0.005)] = 5
            # 6: Peak
            classified[(slope < 2) & (curv > 0.02)] = 6
            # 7: Channel
            classified[(slope < 2) & (curv < -0.005)] = 7
            # 8: Pit
            classified[(slope < 2) & (curv < -0.02)] = 8

            # Save the classified raster
            profile.update(dtype=rasterio.uint8, count=1)
            with rasterio.open(output_path, 'w', **profile) as dst:
                dst.write(classified, 1)

        # Optionally, also save as PNG using RasterProcessing
        try:
            from .raster_processing import RasterProcessing
            raster_proc = RasterProcessing(self.processed_folder)
            output_png_path = output_path.replace('.tif', '.png')
            raster_proc.generate_png_from_tiff(output_path, output_png_path)
        except Exception as e:
            print(f"Could not generate PNG: {e}")

        # Clean up intermediate files if desired
        
        os.remove(slope_path)
        os.remove(curvature_path)

        print(f"Landform classification raster saved to: {output_path}")
        return output_path



    def get_solar_radiation_index(self, boundary_layer_path, output_path):
        """
        Calculate solar radiation index based on DEM, slope, and aspect.
        """
        import rasterio
        import numpy as np
        from PIL import Image
        
        print("Calculating solar radiation index...")
        dem_path = os.path.join(self.processed_folder, "extracted_dem.tif")
        slope_path = os.path.join(self.processed_folder, "sri_slope.tif")
        aspect_path = os.path.join(self.processed_folder, "sri_aspect.tif")
        
        try:
            # 1. Extract DEM for the boundary
            self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")
            print("Back from extract_dem.. entering slope calculation...")

            # 2. Generate slope using simple GDAL approach
            reproj_dem_path = os.path.join(self.processed_folder, "rep_dem_slope.tif")
            reproj_slope_path = os.path.join(self.processed_folder, "rep_slope.tif")
            
            # Reproject DEM to projected coordinate system for slope calculation
            self.utils.reproject_raster(dem_path, reproj_dem_path, "EPSG:32643")
            
            # Run simple GDAL slope command
            subprocess.run(["gdaldem", "slope", reproj_dem_path, reproj_slope_path, "-compute_edges"], check=True)
            
            # Handle NoData values and reproject back to geographic
            self.utils.handle_nodata(reproj_slope_path)
            
            # Remove existing slope file and save new one
            if os.path.exists(slope_path):
                os.remove(slope_path)
            self.utils.reproject_raster(reproj_slope_path, slope_path, "EPSG:4326")
            
            # Clean up temporary files
            if os.path.exists(reproj_dem_path):
                os.remove(reproj_dem_path)
            if os.path.exists(reproj_slope_path):
                os.remove(reproj_slope_path)
            
            # Aspect
            self.get_aspect_from_dem(dem_path, aspect_path)

            # 3. Read slope and aspect
            with rasterio.open(slope_path) as slope_src, rasterio.open(aspect_path) as aspect_src:
                slope = slope_src.read(1)
                aspect = aspect_src.read(1)
                profile = slope_src.profile

                # Convert degrees to radians
                slope_rad = np.deg2rad(slope)
                aspect_rad = np.deg2rad(aspect)

                # 4. Calculate SRI (relative, higher = more solar exposure)
                # SRI = cos(slope) * cos(aspect - 180°)
                sri = np.cos(slope_rad) * np.cos(aspect_rad - np.pi)

                # Normalize SRI to 0-100 for visualization
                sri_min, sri_max = np.nanmin(sri), np.nanmax(sri)
                if sri_max != sri_min:
                    sri_norm = ((sri - sri_min) / (sri_max - sri_min) * 100).astype(np.uint8)
                else:
                    sri_norm = np.full_like(sri, 50, dtype=np.uint8)

            # 5. Save SRI as GeoTIFF
            profile.update(dtype=rasterio.float32, count=1)
            with rasterio.open(output_path, 'w', **profile) as dst:
                dst.write(sri.astype(rasterio.float32), 1)

            # 6. Save SRI as PNG for visualization
            sri_png_path = output_path.replace('.tif', '.png')
            Image.fromarray(sri_norm).save(sri_png_path)

            # 7. Clean up intermediate files
            if os.path.exists(dem_path):
                os.remove(dem_path)
            if os.path.exists(slope_path):
                os.remove(slope_path)
            if os.path.exists(aspect_path):
                os.remove(aspect_path)

            print(f"Solar radiation index raster saved to: {output_path}")
            return output_path
            
        except Exception as e:
            print(f"Error calculating solar radiation index: {e}")
            # Create a simple fallback output
            try:
                with rasterio.open(dem_path) as src:
                    data = src.read(1)
                    profile = src.profile
                    
                    # Simple fallback: use elevation as proxy for solar exposure
                    normalized = ((data - np.nanmin(data)) / (np.nanmax(data) - np.nanmin(data)) * 100).astype(np.float32)
                    
                    profile.update(dtype=rasterio.float32, count=1)
                    with rasterio.open(output_path, 'w', **profile) as dst:
                        dst.write(normalized, 1)
                    
                    return output_path
            except Exception as fallback_error:
                print(f"Fallback also failed: {fallback_error}")
                raise e
