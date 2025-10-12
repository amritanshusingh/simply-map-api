import os
import rasterio
import numpy as np
from rasterio.warp import calculate_default_transform, reproject, Resampling
import requests
import geopandas as gpd
from rasterio.mask import mask
import sys

class Utils:
    def __init__(self, processed_folder):
        self.processed_folder = processed_folder

    def extract_dem(self, boundary_layer, output_path, dem_type="srtm"):
        """
        Extract DEM for the given boundary GeoDataFrame and save it as a GeoTIFF.
        """
        API_KEY = os.getenv("OPENTOPOGRAPHY_API_KEY")
        
        if not API_KEY:
            raise ValueError("OpenTopography API key not found. Please set OPENTOPOGRAPHY_API_KEY in your .env file.")

        try:
            print(f"Starting DEM extraction for {output_path}...")

            # Load the boundary layer as a GeoDataFrame
            if isinstance(boundary_layer, str):  # Check if it's a file path
                boundary_gdf = gpd.read_file(boundary_layer)
            else:
                boundary_gdf = boundary_layer

            # Reproject boundary to EPSG:4326 (required for DEM extraction)
            boundary_gdf = boundary_gdf.to_crs(epsg=4326)

            # Get bounding box of the boundary layer
            bounds = boundary_gdf.total_bounds  # [minx, miny, maxx, maxy]

            # Fetch DEM based on the selected type
            if dem_type == "srtm":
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
            elif dem_type == "copernicus":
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
            print(f"Saving DEM to {output_path}...")
            with open(output_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            print(f"DEM extraction completed: {output_path}")
            return output_path

        except Exception as e:
            print(f"Error during DEM extraction: {e}")
            raise

    
    from rasterio.errors import CRSError

    def reproject_raster(self, input_path, output_path, target_crs):
        """
        Reproject a raster to the specified CRS.
        """
        print(f"Reprojecting raster {input_path} to {target_crs}...")
        try:
            with rasterio.open(input_path) as src:
                # Validate source CRS
                if src.crs is None:
                    raise CRSError(f"Source raster {input_path} does not have a defined CRS.")

                # Validate target CRS
                if not isinstance(target_crs, str) or not target_crs.startswith("EPSG:"):
                    raise CRSError(f"Invalid target CRS: {target_crs}")

                # Calculate the transform and dimensions for the target CRS
                transform, width, height = calculate_default_transform(
                    src.crs, target_crs, src.width, src.height, *src.bounds
                )
                profile = src.profile
                profile.update({
                    'crs': target_crs,
                    'transform': transform,
                    'width': width,
                    'height': height
                })

                # Reproject and write to the output file
                with rasterio.open(output_path, 'w', **profile) as dst:
                    reproject(
                        source=rasterio.band(src, 1),
                        destination=rasterio.band(dst, 1),
                        src_transform=src.transform,
                        src_crs=src.crs,
                        dst_transform=transform,
                        dst_crs=target_crs,
                        resampling=Resampling.nearest
                    )
            print(f"Reprojected raster saved to: {output_path}")
        except CRSError as crs_error:
            print(f"CRS Error: {crs_error}")
            raise
        except Exception as e:
            print(f"Error reprojecting raster: {e}")
            raise
    
    def handle_nodata(self, input_path, fill_value=0):
        """
        Handle NoData values in a raster file by replacing them with a specified fill value
        and ensuring the raster does not have transparency.
        """
        print("Handling No Data Values")

        temp_path = input_path + ".tmp"  # Temporary file to avoid file lock issues

        try:
            with rasterio.open(input_path) as src:
                data = src.read(1)
                nodata = src.nodata

                # Replace NoData values with the fill value
                if nodata is not None:
                    data = np.where(data == nodata, fill_value, data)

                # Update the raster profile
                profile = src.profile
                profile.pop('nodata', None)  # Remove the nodata field to avoid transparency

                # Save the updated raster to a temporary file
                with rasterio.open(temp_path, "w", **profile) as dst:
                    dst.write(data, 1)

            # Replace the original file with the updated raster
            os.replace(temp_path, input_path)
            print(f"Handled NoData values in {input_path}, replaced with {fill_value}.")

        except Exception as e:
            print(f"Error handling NoData values: {e}")
            # Clean up the temporary file if an error occurs
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise
        
    def align_raster(self, input_raster, reference_raster):
        """
        Align the input raster to match the extent, resolution, and CRS of the reference raster.
        The aligned raster is saved back to the input raster itself.
        """
        print(f"Aligning raster {input_raster} to match {reference_raster}...")
        temp_path = input_raster + ".tmp"  # Temporary file to avoid file lock issues

        try:
            with rasterio.open(reference_raster) as ref_src:
                ref_transform = ref_src.transform
                ref_crs = ref_src.crs
                ref_width = ref_src.width
                ref_height = ref_src.height

                with rasterio.open(input_raster) as src:
                    # Calculate the transform and dimensions for alignment
                    transform, width, height = calculate_default_transform(
                        src.crs, ref_crs, ref_width, ref_height, *ref_src.bounds
                    )
                    profile = src.profile
                    profile.update({
                        'crs': ref_crs,
                        'transform': transform,
                        'width': width,
                        'height': height
                    })

                    # Reproject and align the raster
                    with rasterio.open(temp_path, "w", **profile) as dst:
                        reproject(
                            source=rasterio.band(src, 1),
                            destination=rasterio.band(dst, 1),
                            src_transform=src.transform,
                            src_crs=src.crs,
                            dst_transform=transform,
                            dst_crs=ref_crs,
                            resampling=Resampling.nearest
                        )

            # Replace the original file with the aligned raster
            os.replace(temp_path, input_raster)
            print(f"Aligned raster saved to: {input_raster}")

        except Exception as e:
            print(f"Error aligning raster: {e}")
            # Clean up the temporary file if an error occurs
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise
    
    def save_raster(self, array, output_path, crs=None, transform=None):
        """
        Save a NumPy array as a GeoTIFF raster with the specified CRS and transform.
        """
        if array is None:
            raise ValueError("Input array is None. Cannot save raster.")
        if crs is None or transform is None:
            raise ValueError("CRS and transform must be provided to save a georeferenced raster.")

        print(f"Saving raster to {output_path}...")
        with rasterio.open(
            output_path,
            "w",
            driver="GTiff",
            height=array.shape[0],
            width=array.shape[1],
            count=1,
            dtype=array.dtype.name,
            crs=crs,  # Set CRS
            transform=transform  # Set transform
        ) as dst:
            dst.write(array, 1)
        print(f"Raster saved to: {output_path}")

    def normalize_raster(self, raster_path):
        """
        Normalize a raster's DN values to the range 0–100 and overwrite the original file.
        """
        print(f"Normalizing raster: {raster_path}")
        with rasterio.open(raster_path, "r+") as src:
            # Read the raster data
            data = src.read(1).astype(float)  # Read the first band as float
            profile = src.profile

            # Mask NoData values
            nodata = profile.get('nodata', None)
            if nodata is not None:
                mask = data == nodata
            else:
                mask = np.zeros_like(data, dtype=bool)

            # Calculate min and max, ignoring NoData values
            data_min = np.min(data[~mask])
            data_max = np.max(data[~mask])

            # Normalize the data to the range 0–100
            normalized_data = (data - data_min) / (data_max - data_min) * 100
            normalized_data[mask] = nodata  # Reapply the NoData mask

            # Overwrite the original raster with normalized data
            src.write(normalized_data.astype(rasterio.float32), 1)

        print(f"Raster normalized and saved in-place: {raster_path}")



    def reprocess_layer(self, layer_path):
        """
        Reprocess a layer (e.g., reproject or clean geometries).
        """
        print(f"Reprocessing layer: {layer_path}")
        gdf = gpd.read_file(layer_path)
        gdf = gdf.to_crs("EPSG:4326")  # Example: Reproject to WGS84
        output_path = os.path.join(self.processed_folder, "reprocessed_layer.shp")
        gdf.to_file(output_path)
        print(f"Reprocessed layer saved to: {output_path}")
        return output_path

    def upload_kml(self, kml_path):
        """
        Upload and process a KML file.
        """
        print(f"Uploading KML: {kml_path}")
        gdf = gpd.read_file(kml_path)
        output_path = os.path.join(self.processed_folder, "uploaded_kml.geojson")
        gdf.to_file(output_path, driver="GeoJSON")
        print(f"KML uploaded and saved as GeoJSON: {output_path}")
        return output_path

    def upload_shapefile(self, shapefile_path):
        """
        Upload and process a shapefile.
        """
        print(f"Uploading shapefile: {shapefile_path}")
        gdf = gpd.read_file(shapefile_path)
        output_path = os.path.join(self.processed_folder, "uploaded_shapefile.geojson")
        gdf.to_file(output_path, driver="GeoJSON")
        print(f"Shapefile uploaded and saved as GeoJSON: {output_path}")
        return output_path

    def extract_zip(self, zip_path, extract_to):
        """
        Extract a ZIP file.
        """
        print(f"Extracting ZIP: {zip_path}")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_to)
        print(f"Extracted to: {extract_to}")

    def convert_shapefile_to_geojson(self, shapefile_path, output_geojson_path):
        """
        Convert a shapefile to GeoJSON format.
        """
        print(f"Converting shapefile to GeoJSON: {shapefile_path}")
        gdf = gpd.read_file(shapefile_path)
        gdf.to_file(output_geojson_path, driver="GeoJSON")
        print(f"GeoJSON saved to: {output_geojson_path}")

    def upload_raster(self, raster_path):
        """
        Upload and process a raster file.
        """
        print(f"Uploading raster: {raster_path}")
        with rasterio.open(raster_path) as src:
            print(f"Raster CRS: {src.crs}, Dimensions: {src.width}x{src.height}")
        return raster_path

    def generate_png_from_tiff(self, tiff_path, output_png_path):
        """
        Generate a PNG image from a TIFF file.
        """
        print(f"Generating PNG from TIFF: {tiff_path}")
        with rasterio.open(tiff_path) as src:
            array = src.read(1)
            img = Image.fromarray(array)
            img.save(output_png_path)
        print(f"PNG saved to: {output_png_path}")
