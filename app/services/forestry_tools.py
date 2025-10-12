import os
import numpy as np
import rasterio
from rasterio.mask import mask
from PIL import Image
from app.services.utils import Utils
from app.services.hydrological_operations import HydrologicalOperations as hydro_ops
from app.services.terrain_analysis import TerrainAnalysis
from whitebox.whitebox_tools import WhiteboxTools
import requests
import geopandas as gpd
import pystac_client
import shutil
from shapely.geometry import box
from tqdm import tqdm





class ForestryTools:
    def __init__(self, processed_folder, uploads_folder):
        self.processed_folder = processed_folder
        self.uploads_folder = uploads_folder
        self.utils = Utils(processed_folder)
        self.terrain_analysis = TerrainAnalysis(processed_folder, uploads_folder)


    def download_landsat_bands_from_kml(kml_path, bands, out_dir, date_range=('2021-01-01', '2023-01-31'), cloud_cover=(0, 20)):
        """
        Download specified Landsat bands for the first scene covering the KML area using satsearch and AWS.
        bands: list of band numbers as strings, e.g., ['2', '4', '5']
        Returns: dict of band_name: file_path
        """
        # 1. Read KML and get bounding box
        gdf = gpd.read_file(kml_path, driver='KML')
        bounds = gdf.total_bounds  # [minx, miny, maxx, maxy]
        min_lon, min_lat, max_lon, max_lat = bounds
        print(f"Searching for scenes in bbox: {min_lon}, {min_lat}, {max_lon}, {max_lat}")

        # 2. Search for Landsat 8 Collection 2 Level-2 scenes on AWS using satsearch
      

        catalog = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
        search = catalog.search(
            collections=["landsat-8-c2-l1"],
            bbox=[77.0, 28.4, 77.5, 28.9],  # New Delhi area
            datetime="2021-01-01/2024-12-31",
            limit=1
        )
        items = list(search.items())
        if items:
            item = items[0]
            print("Scene ID:", item.id)
            # Download Red band (B4)
            url = item.assets["B4"]["href"]
            r = requests.get(url)
            with open("landsat_B4.tif", "wb") as f:
                f.write(r.content)
            print("Downloaded:", url)
        else:
            print("No scenes found.") 
        
        # 3. Use the first scene
        item = items[0]
        scene_id = item.properties['landsat:scene_id']
        print(f"Using scene: {scene_id}")

        # 4. Download bands from AWS
        band_files = {}
        for band in bands:
            # Landsat 8 Collection 2 Level-2 band asset keys are like 'SR_B2', 'SR_B4', 'SR_B5'
            band_asset = f"SR_B{band}"
            if band_asset not in item.assets:
                print(f"Band {band} not found in scene assets.")
                continue
            url = item.assets[band_asset]['href']
            out_path = os.path.join(out_dir, f"{scene_id}_B{band}.TIF")
            print(f"Downloading {url} ...")
            r = requests.get(url, stream=True)
            if r.status_code == 200:
                with open(out_path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
                band_files[band] = out_path
            else:
                print(f"Failed to download {url}")
        return band_files

    @staticmethod
    def download_sentinel2_from_kml_dataspace(kml_path,out_dir,date_range=('2023-01-01', '2023-12-31'),cloud_cover=(0, 20)):
        """
        Download Sentinel-2 L2A imagery for the first scene covering the KML area from dataspace.copernicus.eu.
        Returns: path to the downloaded ZIP file, or None if not found.
        """
        # 1. Read KML and get bounding box
        username = os.getenv("COPERNICUS_USERNAME")
        password = os.getenv("COPERNICUS_PASSWORD")
        
        if not username or not password:
            raise ValueError("Copernicus credentials not found. Please set COPERNICUS_USERNAME and COPERNICUS_PASSWORD in your .env file.")
        
        gdf = gpd.read_file(kml_path, driver='KML')
        bounds = gdf.total_bounds  # [minx, miny, maxx, maxy]
        min_lon, min_lat, max_lon, max_lat = bounds

        # 2. Build OData API query for Sentinel-2 L2A
        api_url = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
        # OData filter for bbox, date, cloud cover, and product type
        bbox_filter = f"geo.intersects(area=geography'SRID=4326;POLYGON(({min_lon} {min_lat},{min_lon} {max_lat},{max_lon} {max_lat},{max_lon} {min_lat},{min_lon} {min_lat}))')"
        date_filter = f"ContentDate/Start ge {date_range[0]}T00:00:00.000Z and ContentDate/End le {date_range[1]}T23:59:59.999Z"
        cloud_filter = f"Attributes/OData.CSC.StringAttribute/any(a:a/Name eq 'CloudCoverPercentage' and cast(a/Value,Edm.Double) ge {cloud_cover[0]} and cast(a/Value,Edm.Double) le {cloud_cover[1]})"
        product_filter = "Collection/Name eq 'SENTINEL-2' and Attributes/OData.CSC.StringAttribute/any(a:a/Name eq 'ProductLevel' and a/Value eq 'Level-2A')"
        full_filter = f"{bbox_filter} and {date_filter} and {cloud_filter} and {product_filter}"

        params = {
            "$filter": full_filter,
            "$top": 1,  # Only get the first matching product
            "$orderby": "ContentDate/Start desc"
        }

        # 3. Search for products
        print("Searching for Sentinel-2 L2A products in area and date range...")
        resp = requests.get(api_url, params=params, auth=(username, password))
        if resp.status_code != 200:
            print("Error querying Copernicus Data Space:", resp.text)
            return None

        results = resp.json().get('value', [])
        if not results:
            print("No Sentinel-2 products found for this area and date.")
            return None

        product = results[0]
        product_id = product['Id']
        product_title = product['Name']
        print(f"Found product: {product_title}")

        # 4. Download product ZIP
        download_url = f"https://zipper.dataspace.copernicus.eu/odata/v1/Products('{product_id}')/$value"
        out_zip = os.path.join(out_dir, f"{product_title}.zip")
        if os.path.exists(out_zip):
            print(f"Product already downloaded: {out_zip}")
            return out_zip

        print(f"Downloading product ZIP: {out_zip}")
        with requests.get(download_url, auth=(username, password), stream=True) as r:
            r.raise_for_status()
            total = int(r.headers.get('content-length', 0))
            with open(out_zip, 'wb') as f, tqdm(
                desc=out_zip, total=total, unit='iB', unit_scale=True
            ) as bar:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
                    bar.update(len(chunk))

        print(f"Downloaded: {out_zip}")
        return out_zip

    def get_evi(self, input_path, red_band, blue_band, nir_band):
        """
        Calculate EVI from the input raster file and save it as a GeoTIFF and PNG.
        Returns paths to the EVI GeoTIFF, PNG, and the raster bounds.
        """
        try:
            with rasterio.open(input_path) as src:
                red = src.read(red_band).astype(float)
                blue = src.read(blue_band).astype(float)
                nir = src.read(nir_band).astype(float)

                # Avoid division by zero
                np.seterr(divide='ignore', invalid='ignore')
                evi = 2.5 * (nir - red) / (nir + 6 * red - 7.5 * blue + 1)

                # Save EVI as a new GeoTIFF
                profile = src.profile
                profile.update(dtype=rasterio.float32, count=1)

                evi_tiff_path_processed = os.path.join(self.processed_folder, "evi_result.tif")
                evi_tiff_path_uploads = os.path.join(self.uploads_folder, "evi_result.tif")
                with rasterio.open(evi_tiff_path_processed, 'w', **profile) as dst:
                    dst.write(evi.astype(rasterio.float32), 1)
                shutil.copy(evi_tiff_path_processed, evi_tiff_path_uploads)  # Copy to uploads folder

                # Get bounds of the raster
                bounds = src.bounds

                # Convert EVI to PNG
                evi_png_path = os.path.join(self.processed_folder, "evi_result.png")
                evi_png_path_uploads = os.path.join(self.uploads_folder, "evi_result.png")
                evi = np.nan_to_num(evi, nan=-1, posinf=-1, neginf=-1)  # Replace invalid values
                scaled_evi = ((evi + 1) / 2 * 255).astype(np.uint8)  # Scale EVI to 0–255
                Image.fromarray(scaled_evi).save(evi_png_path)
                shutil.copy(evi_png_path, evi_png_path_uploads)

                return evi_tiff_path_processed, evi_png_path, bounds

        except Exception as e:
            print(f"Error during EVI calculation: {e}")
            raise

    def get_ndvi(self, input_path, red_band, blue_band):
        """
        Calculate NDVI from the input raster file and save it as a GeoTIFF and PNG.
        Returns paths to the NDVI GeoTIFF, PNG, and the raster bounds.
        """
        try:
            with rasterio.open(input_path) as src:
                red = src.read(red_band)
                blue = src.read(blue_band)

                # Avoid division by zero
                np.seterr(divide='ignore', invalid='ignore')
                ndvi = (red.astype(float) - blue.astype(float)) / (red + blue)

                # Save NDVI as a new GeoTIFF
                profile = src.profile
                profile.update(dtype=rasterio.float32, count=1)

                ndvi_tiff_path_processed = os.path.join(self.processed_folder, "ndvi_result.tif")
                ndvi_tiff_path_uploads = os.path.join(self.uploads_folder, "ndvi_result.tif")
                with rasterio.open(ndvi_tiff_path_processed, 'w', **profile) as dst:
                    dst.write(ndvi.astype(rasterio.float32), 1)
                shutil.copy(ndvi_tiff_path_processed, ndvi_tiff_path_uploads)  # Copy to uploads folder

                # Get bounds of the raster
                bounds = src.bounds

                # Convert NDVI to PNG
                ndvi_png_path = os.path.join(self.processed_folder, "ndvi_result.png")
                ndvi_png_path_uploads = os.path.join(self.uploads_folder, "ndvi_result.png")
                ndvi = np.nan_to_num(ndvi, nan=-1, posinf=-1, neginf=-1)  # Replace invalid values
                scaled_ndvi = ((ndvi + 1) / 2 * 255).astype(np.uint8)  # Scale NDVI to 0–255
                Image.fromarray(scaled_ndvi).save(ndvi_png_path)
                shutil.copy(ndvi_png_path, ndvi_png_path_uploads)

                return ndvi_tiff_path_processed, ndvi_png_path, bounds

        except Exception as e:
            print(f"Error during NDVI calculation: {e}")
            raise

    def get_dem(self, boundary_layer_path, dem_type="srtm"):
        """
        Download and extract DEM for the given boundary layer.
        Returns paths to the clipped DEM (GeoTIFF), PNG, bounds, and CRS.
        """
        API_KEY = os.getenv("OPENTOPOGRAPHY_API_KEY")
        
        if not API_KEY:
            raise ValueError("OpenTopography API key not found. Please set OPENTOPOGRAPHY_API_KEY in your .env file.")

        # Prepare output paths
        base_name = f"{dem_type}_clipped"
        output_tiff_path = os.path.join(self.processed_folder, f"{base_name}.tif")
        upload_tiff_path = os.path.join(self.uploads_folder, f"{base_name}.tif")
        output_png_path = os.path.join(self.uploads_folder, f"{base_name}.png")

        # Load the boundary layer
        boundary_gdf = gpd.read_file(boundary_layer_path)
        if boundary_gdf.crs is None:
            raise ValueError("Boundary layer does not have a defined CRS.")

        # Reproject to EPSG:4326 (required for DEMs)
        boundary_gdf = boundary_gdf.to_crs(epsg=4326)

        # Get bounding box of the boundary layer
        bounds = boundary_gdf.total_bounds  # [minx, miny, maxx, maxy]

        # Fetch DEM based on the selected type
        if dem_type == 'srtm':
            api_url = "https://portal.opentopography.org/API/globaldem"
            params = {
                "demtype": "SRTMGL1",  # SRTM 30M
                "south": bounds[1],
                "north": bounds[3],
                "west": bounds[0],
                "east": bounds[2],
                "outputFormat": "GTiff",
                "API_Key": API_KEY
            }
        elif dem_type == 'copernicus':
            api_url = "https://portal.opentopography.org/API/globaldem"
            params = {
                "demtype": "COP30",  # Copernicus 30M
                "south": bounds[1],
                "north": bounds[3],
                "west": bounds[0],
                "east": bounds[2],
                "outputFormat": "GTiff",
                "API_Key": API_KEY
            }
        else:
            raise ValueError("Unsupported DEM type.")

        # Fetch the DEM data
        print(f"Fetching DEM from {api_url}...")
        response = requests.get(api_url, params=params, stream=True)
        if response.status_code != 200:
            raise ValueError(f"Failed to fetch DEM: {response.text}")

        # Save the DEM file locally
        print(f"Saving DEM to {output_tiff_path}...")
        with open(output_tiff_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        # Clip the DEM to the boundary
        with rasterio.open(output_tiff_path) as src:
            out_image, out_transform = mask(src, boundary_gdf.geometry, crop=True)
            out_meta = src.meta.copy()
            out_meta.update({
                "driver": "GTiff",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform
            })
            clipped_tiff_path = os.path.join(self.processed_folder, f"{base_name}_final.tif")
            with rasterio.open(clipped_tiff_path, "w", **out_meta) as dest:
                dest.write(out_image)

        # Copy the clipped DEM to the uploads folder
        shutil.copy(clipped_tiff_path, upload_tiff_path)

        # Generate PNG for visualization in the uploads folder
        with rasterio.open(clipped_tiff_path) as src:
            data = src.read(1)
            data = np.nan_to_num(data, nan=0)
            scaled = ((data - np.min(data)) / (np.max(data) - np.min(data)) * 255).astype(np.uint8)
            img = Image.fromarray(scaled)
            img.save(output_png_path)

        # Prepare response
        bounds_out = [out_transform[2], out_transform[5], out_transform[2] + out_transform[0] * out_image.shape[2], out_transform[5] + out_transform[4] * out_image.shape[1]]
        crs_out = "EPSG:4326"

        return {
            "file_path": f"/uploads/{os.path.basename(output_png_path)}",
            "file_name": os.path.basename(output_png_path),
            "bounds": bounds_out,
            "crs": crs_out
        }

    def get_waterbody_suitability_raster(self, boundary_layer_path):
        """
        Generate all required rasters and calculate site suitability for waterbody.
        Deletes all intermediate rasters after writing the output.
        """
        print("Generating site suitability raster for waterbody...")
        output_path = os.path.join(self.processed_folder, "waterbody_suitability_raster.tif")

        try:
            # Step 1: Extract DEM using Utils
            dem_path = os.path.join(self.processed_folder, "extracted_dem.tif")
            self.utils.extract_dem(boundary_layer_path, dem_path, dem_type="srtm")

            # Step 2: Generate required hydrological rasters
            from app.services.hydrological_operations import HydrologicalOperations
            hydro_ops = HydrologicalOperations(self.processed_folder)

            # Supporting rasters
            filled_dem_path = hydro_ops.get_filled_dem(dem_path)
            flow_dir_path = hydro_ops.get_flow_direction(filled_dem_path)

            # Main rasters for calculation
            flow_acc_path = hydro_ops.get_flow_accumulation(flow_dir_path)
            stream_raster_path = hydro_ops.get_stream_raster(flow_acc_path)

            # Calculate slope from DEM using simple GDAL approach
            import subprocess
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

            twi_path = hydro_ops.get_twi(slope_path,filled_dem_path)
            strahler_path = hydro_ops.get_strahler_network(filled_dem_path, flow_acc_path, flow_dir_path, stream_raster_path)["strahler_raster_path"]
            sub_basin_path = hydro_ops.get_strahler_network(filled_dem_path, flow_acc_path, flow_dir_path, stream_raster_path)["sub_basin_path"]
            profile_curvature_path = hydro_ops.get_curvature(filled_dem_path)["profile_curvature_path"]


            dist2strms_path = hydro_ops.get_dist2streams(flow_dir_path,stream_raster_path)
            ruggedness_path = self.terrain_analysis.get_ruggedness_from_dem(dem_path)

            
            # Step 3: Align all rasters to match the flow accumulation raster
            self.utils.align_raster(slope_path, flow_acc_path)
            self.utils.align_raster(twi_path, flow_acc_path)
            self.utils.align_raster(strahler_path, flow_acc_path)
            self.utils.align_raster(sub_basin_path, flow_acc_path)
            self.utils.align_raster(profile_curvature_path, flow_acc_path)
            self.utils.align_raster(ruggedness_path, flow_acc_path)
            self.utils.align_raster(dist2strms_path, flow_acc_path)

           # Step 1: Open all input rasters
            with rasterio.open(flow_acc_path) as flow_acc, \
                 rasterio.open(slope_path) as dem_slope, \
                 rasterio.open(strahler_path) as strahler_raster, \
                 rasterio.open(sub_basin_path) as sub_basin, \
                 rasterio.open(profile_curvature_path) as crv_profile_curvature, \
                 rasterio.open(twi_path) as twi, \
                 rasterio.open(ruggedness_path) as dem_ruggedness, \
                 rasterio.open(dist2strms_path) as dist2strms:

                # Step 2: Read raster data into NumPy arrays
                flow_acc_data = flow_acc.read(1)
                dem_slope_data = dem_slope.read(1)
                strahler_raster_data = strahler_raster.read(1)
                sub_basin_data = sub_basin.read(1)
                crv_profile_curvature_data = crv_profile_curvature.read(1)
                twi_data = twi.read(1)
                dem_ruggedness_data = dem_ruggedness.read(1)
                dist2strms_data = dist2strms.read(1)

                # Step 3: Initialize suitability array
                suitability = np.zeros_like(flow_acc_data, dtype=np.uint8)

                # Step 4: Apply suitability formula
                for i in range(flow_acc_data.shape[0]):  # Rows
                    for j in range(flow_acc_data.shape[1]):  # Columns
                        conditions_met = 0

                        # Check each condition
                        if 200 <= flow_acc_data[i, j] <= 2000:
                            conditions_met += 1
                        if 2 <= dem_slope_data[i, j] <= 4:
                            conditions_met += 1
                        if 2 <= strahler_raster_data[i, j] <= 4:
                            conditions_met += 1
                        if 50 <= sub_basin_data[i, j] <= 75:
                            conditions_met += 1
                        if crv_profile_curvature_data[i, j] <= 0:
                            conditions_met += 1
                        if 8 <= twi_data[i, j] <= 11:
                            conditions_met += 1
                        if dem_ruggedness_data[i, j] < 1.1:
                            conditions_met += 1
                        #if dist2strms_data[i, j] < 30:
                        #    conditions_met += 1

                        # Assign suitability value based on the number of conditions met
                        if conditions_met == 7:
                            suitability[i, j] = 4
                        elif conditions_met == 6:
                            suitability[i, j] = 3
                        elif conditions_met == 5:
                            suitability[i, j] = 2
                        else:
                            suitability[i, j] = 1

                # Step 5: Save the suitability raster
                profile = flow_acc.profile
                profile.update(dtype=rasterio.uint8, nodata=0)

                with rasterio.open(output_path, 'w', **profile) as dst:
                    dst.write(suitability, 1)

           
                print(f"Site suitability raster saved to: {output_path}")

            # Step 5: Delete all intermediate rasters
            intermediate_rasters = [
                dem_path, filled_dem_path, flow_dir_path, flow_acc_path,
                slope_path, twi_path, strahler_path, profile_curvature_path, ruggedness_path
            ]
            for raster in intermediate_rasters:
                if os.path.exists(raster):
                    os.remove(raster)
                    print(f"Deleted intermediate raster: {raster}")

            return output_path

        except Exception as e:
            print(f"Error generating site suitability raster: {e}")
            raise


    def get_best_watchtower_sites(self, dem_path, output_path, max_candidates=50000):
        import subprocess

        """
        For each DN=3 pixel in landform classification, perform GDAL viewshed analysis and
        write the number of visible pixels as the DN value in the output raster.
        Limits to max_candidates for performance (default 100).
        """
        # 1. Landform classification
        from app.services.terrain_analysis import TerrainAnalysis
        terrain_analysis = TerrainAnalysis(self.processed_folder, "uploads")
        landform_classification_path = os.path.join(self.processed_folder, "landform_classification.tif")
        terrain_analysis.get_landform_classification_from_dem(dem_path, landform_classification_path)

        # 2. Load landform classification raster
        with rasterio.open(landform_classification_path) as lc_src:
            lc = lc_src.read(1)
            lc_profile = lc_src.profile

        # 3. Load DEM
        with rasterio.open(dem_path) as dem_src:
            dem_profile = dem_src.profile

        # 4. Prepare output raster
        output = np.zeros_like(lc, dtype=np.uint32)

        # 5. Find all DN=3 pixels (candidate sites)
        candidate_indices = np.argwhere(lc == 3)
        print(f"Found {len(candidate_indices)} candidate watchtower locations.")

        # Optionally limit number of candidates for performance
        if len(candidate_indices) > max_candidates:
            print(f"Limiting to first {max_candidates} candidates for performance.")
            candidate_indices = candidate_indices[:max_candidates]

        # 6. For each candidate pixel, perform GDAL viewshed analysis
        for idx, (row, col) in enumerate(candidate_indices):
            with rasterio.open(dem_path) as src:
                x, y = src.xy(row, col)
                bounds = src.bounds
                if not (bounds.left <= x <= bounds.right and bounds.bottom <= y <= bounds.top):
                    print(f"Observer {idx} at ({x},{y}) is outside DEM bounds {bounds}, skipping.")
                    continue

            viewshed_output = os.path.abspath(os.path.join(os.path.dirname(dem_path), f"gdal_viewshed_{idx}.tif"))

            # Run gdal_viewshed
            cmd = [
                "gdal_viewshed",
                "-b", "1",
                "-oz", "10",  # observer height
                "-ox", str(x),
                "-oy", str(y),
                dem_path,
                viewshed_output
            ]
            try:
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except subprocess.CalledProcessError as e:
                print(f"GDAL viewshed failed for observer {idx}: {e.stderr.decode()}")
                continue

            if not os.path.exists(viewshed_output):
                print(f"Viewshed output not created for observer {idx}")
                continue

            # Read viewshed result and count visible pixels
            try:
                with rasterio.open(viewshed_output) as vs_src:
                    vs = vs_src.read(1)
                    visible_count = np.sum(vs == 255)  # 255 means visible in GDAL viewshed
                output[row, col] = visible_count
            except Exception as e:
                print(f"Error reading viewshed output for observer {idx}: {e}")

            # Clean up temp file
            try:
                os.remove(viewshed_output)
            except Exception:
                pass

            print(f"Processed candidate {idx+1}/{len(candidate_indices)}: Visible area = {visible_count} pixels")

        # 7. Save output raster
        lc_profile.update(dtype=rasterio.uint32, count=1)
        with rasterio.open(output_path, 'w', **lc_profile) as dst:
            dst.write(output, 1)

        print(f"Best watchtower site raster saved to: {output_path}")
        return output_path
       
