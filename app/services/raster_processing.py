import rasterio
import rasterio.features
import rasterio.warp
from rasterio.mask import mask
import os
import numpy as np
from PIL import Image
import shutil
import geopandas as gpd
import subprocess
import json


class RasterProcessing:
    def __init__(self, processed_folder):
        self.processed_folder = processed_folder

    def compare_georeferencing(self, raster1, raster2):
        """
        Compare georeferencing of two rasters.
        """
        print(f"Comparing georeferencing of {raster1} and {raster2}")
        with rasterio.open(raster1) as src1, rasterio.open(raster2) as src2:
            return src1.transform == src2.transform and src1.crs == src2.crs


    def perform_classification(self, raster_path, rules, output_tiff_path, output_png_path):
        """
        Perform raster reclassification and save both GeoTIFF and PNG outputs.
        Returns all relevant output info.
        """
        with rasterio.open(raster_path) as src:
            data = src.read()  # Read all bands
            transform = src.transform
            crs = src.crs

            # Use only the first band for reclassification
            single_band_data = data[0]

            # Parse rules: "10-20:1,21-30:2" etc.
            reclassified_data = np.copy(single_band_data)
            for rule in rules.split(','):
                range_part, new_value = rule.split(':')
                min_val, max_val = map(int, range_part.split('-'))
                new_value = int(new_value)
                reclassified_data[(single_band_data >= min_val) & (single_band_data <= max_val)] = new_value

            # Save the reclassified raster as a GeoTIFF
            with rasterio.open(
                output_tiff_path,
                'w',
                driver='GTiff',
                height=reclassified_data.shape[0],
                width=reclassified_data.shape[1],
                count=1,
                dtype=reclassified_data.dtype,
                crs=crs,
                transform=transform
            ) as dst:
                dst.write(reclassified_data, 1)
            print(f"Reclassified GeoTIFF saved at: {output_tiff_path}")

            # Save PNG
            self.generate_png_from_tiff(output_tiff_path, output_png_path)
            print(f"Reclassified PNG saved at: {output_png_path}")

            # Prepare response info
            bounds = [transform[2], transform[5], transform[2] + transform[0] * reclassified_data.shape[1], transform[5] + transform[4] * reclassified_data.shape[0]]
            return {
                "file_path": output_tiff_path,
                "file_name": os.path.basename(output_tiff_path),
                "bounds": bounds,
                "crs": crs.to_string()
            }

    def generate_png_from_tiff(self, tiff_path, png_path):
        """
        Generate a PNG file from a TIFF file.
        """
        with rasterio.open(tiff_path) as src:
            band_count = src.count
            if band_count == 1:
                data = src.read(1).astype("float32")
                data = np.nan_to_num(data, nan=-1, posinf=-1, neginf=-1)
                scaled_data = ((data - data.min()) / (data.max() - data.min()) * 255).astype(np.uint8)
                Image.fromarray(scaled_data).save(png_path)
            else:
                data = src.read([1, 2, 3]).astype("uint8")
                data = np.moveaxis(data, 0, -1)
                Image.fromarray(data).save(png_path)
        print(f"PNG file saved at: {png_path}")

        
    def perform_raster_clipping(self, raster_path, vector_path, output_tiff_path):
        """
        Clip a raster using a vector file (KML/GeoJSON/Shape), save the result, and return output info.
        """
        # Read the vector file (boundary)
        vector_gdf = gpd.read_file(vector_path)
        if vector_gdf.crs is None:
            raise ValueError("Vector file does not have a defined CRS.")

        # Read the raster file
        with rasterio.open(raster_path) as src:
            # Reproject vector to raster CRS if needed
            if vector_gdf.crs != src.crs:
                vector_gdf = vector_gdf.to_crs(src.crs)
            shapes = [geom for geom in vector_gdf.geometry]

            # Mask the raster with the vector shapes
            out_image, out_transform = mask(src, shapes, crop=True)
            out_meta = src.meta.copy()
            out_meta.update({
                "driver": "GTiff",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform
            })

            # Save the clipped raster
            with rasterio.open(output_tiff_path, "w", **out_meta) as dest:
                dest.write(out_image)
            print(f"Clipped raster saved at: {output_tiff_path}")

            bounds = rasterio.transform.array_bounds(out_image.shape[1], out_image.shape[2], out_transform)
            return {
                "file_path": output_tiff_path,
                "file_name": os.path.basename(output_tiff_path),
                "bounds": bounds,
                "crs": str(src.crs)
            }

    def perform_raster_to_vector(self, raster_path, output_shp_path):
        """
        Convert a raster to a vector (Shapefile) format with optimizations to prevent hanging.
        """
        with rasterio.open(raster_path) as src:
            image = src.read(1)  # Read the first band
            transform = src.transform
            crs = src.crs
            
            # Create a mask for non-zero values and filter out NoData
            mask = (image > 0) & (image != src.nodata) if src.nodata is not None else (image > 0)
            
            valid_pixels = np.sum(mask)
            print(f"Processing raster with {valid_pixels} valid pixels out of {image.size} total pixels")
            
            if valid_pixels == 0:
                # Create empty shapefile if no valid pixels
                import geopandas as gpd
                from shapely.geometry import Polygon
                empty_gdf = gpd.GeoDataFrame([], columns=['value'], geometry=[], crs=crs)
                empty_gdf.to_file(output_shp_path, driver="ESRI Shapefile")
                print(f"Empty shapefile saved at: {output_shp_path}")
                return {
                    "file_path": output_shp_path,
                    "file_name": os.path.basename(output_shp_path),
                    "feature_count": 0,
                    "message": "No valid pixels found in raster"
                }

            # Feature limit to prevent excessive processing time
            max_features = None  # No limit - process all features
            
            try:
                # Vectorize the raster with connectivity to reduce number of features
                shapes = rasterio.features.shapes(image, transform=transform, mask=mask, connectivity=8)

                # Convert shapes to geometries with no limits
                geometries = []
                values = []
                feature_count = 0
                
                print("Starting vectorization...")
                for shape, value in shapes:
                    # Convert to shapely geometry
                    from shapely.geometry import shape as shapely_shape
                    geom = shapely_shape(shape)
                    
                    # Skip very small features to reduce count
                    if geom.area > 0:
                        geometries.append(geom)
                        values.append(int(value))
                        feature_count += 1
                        
                        # Progress update every 1000 features for large datasets
                        if feature_count % 1000 == 0:
                            print(f"Processed {feature_count} features...")

                print(f"Generated {len(geometries)} vector features")

                # Create GeoDataFrame and save as shapefile
                import geopandas as gpd
                gdf = gpd.GeoDataFrame({'value': values}, geometry=geometries, crs=crs)
                gdf.to_file(output_shp_path, driver="ESRI Shapefile")
                print(f"Vectorized shapefile saved at: {output_shp_path}")

                return {
                    "file_path": output_shp_path,
                    "file_name": os.path.basename(output_shp_path),
                    "feature_count": len(geometries),
                    "message": f"Successfully vectorized {len(geometries)} features from {valid_pixels} valid pixels"
                }
                
            except Exception as e:
                print(f"Error during vectorization: {e}")
                # Create a simplified version with just bounding boxes
                return self._create_simplified_shapefile(image, transform, crs, output_shp_path, mask)
                
    def _create_simplified_shapefile(self, image, transform, crs, output_shp_path, mask):
        """
        Create a simplified shapefile output when full vectorization fails.
        """
        print("Creating simplified shapefile output...")
        
        # Find connected components and create bounding boxes
        from scipy.ndimage import label
        from shapely.geometry import Polygon
        import geopandas as gpd
        
        labeled_array, num_features = label(mask)
        
        geometries = []
        region_ids = []
        max_boxes = 100  # Maximum number of bounding boxes
        
        for i in range(1, min(num_features + 1, max_boxes + 1)):
            coords = np.where(labeled_array == i)
            if len(coords[0]) > 0:
                min_row, max_row = coords[0].min(), coords[0].max()
                min_col, max_col = coords[1].min(), coords[1].max()
                
                # Convert to geographic coordinates
                min_x, max_y = transform * (min_col, min_row)
                max_x, min_y = transform * (max_col, max_row)
                
                # Create bounding box polygon
                bbox = Polygon([(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)])
                geometries.append(bbox)
                region_ids.append(i)
        
        # Create GeoDataFrame and save as shapefile
        gdf = gpd.GeoDataFrame({'region_id': region_ids, 'simplified': [True] * len(region_ids)}, 
                              geometry=geometries, crs=crs)
        gdf.to_file(output_shp_path, driver="ESRI Shapefile")
        print(f"Simplified shapefile saved at: {output_shp_path}")
        
        return {
            "file_path": output_shp_path,
            "file_name": os.path.basename(output_shp_path),
            "feature_count": len(geometries),
            "message": f"Created simplified vector with {len(geometries)} bounding box features"
        }

    def perform_raster_algebra(self, raster_paths, expression, output_tiff_path, output_png_path):
        """
        Perform raster algebra using an expression and a list of raster paths.
        Saves both GeoTIFF and PNG, returns output info.
        """
        # Use the first raster as reference
        with rasterio.open(raster_paths[0]) as ref_src:
            ref_transform = ref_src.transform
            ref_crs = ref_src.crs
            ref_shape = (ref_src.height, ref_src.width)

        # Reproject and align all rasters to the reference raster
        aligned_rasters = {}
        for i, path in enumerate(raster_paths):
            with rasterio.open(path) as src:
                data = src.read(1)
                transform, width, height = rasterio.warp.calculate_default_transform(
                    src.crs, ref_crs, ref_shape[1], ref_shape[0], *src.bounds
                )
                aligned_data = np.zeros(ref_shape, dtype=data.dtype)
                rasterio.warp.reproject(
                    source=data,
                    destination=aligned_data,
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=ref_transform,
                    dst_crs=ref_crs,
                    resampling=rasterio.enums.Resampling.nearest
                )
                aligned_rasters[f"raster{i+1}"] = aligned_data

        # Evaluate the algebraic expression
        result = eval(expression, {}, aligned_rasters)

        # Save the result as a GeoTIFF
        with rasterio.open(raster_paths[0]) as src:
            meta = src.meta.copy()
            meta.update(dtype=result.dtype, count=1, transform=ref_transform, crs=ref_crs)
            with rasterio.open(output_tiff_path, "w", **meta) as dest:
                dest.write(result, 1)
        print(f"Algebra result GeoTIFF saved at: {output_tiff_path}")

        # Normalize and save as PNG
        normalized_result = (result - result.min()) / (result.max() - result.min()) * 255
        normalized_result = normalized_result.astype(np.uint8)
        Image.fromarray(normalized_result).save(output_png_path)
        print(f"Algebra result PNG saved at: {output_png_path}")

        bounds = [ref_transform[2], ref_transform[5], ref_transform[2] + ref_transform[0] * ref_shape[1], ref_transform[5] + ref_transform[4] * ref_shape[0]]
        return {
            "file_path": output_tiff_path,
            "file_name": os.path.basename(output_tiff_path),
            "bounds": bounds
        }

    def generate_png_from_tif(self, tif_path, png_path):
        """
        Generate a PNG file from a TIFF file.
        """
        with rasterio.open(tif_path) as src:
            band_count = src.count

            if band_count == 1:
                # Single-band data (e.g., NDVI)
                data = src.read(1).astype("float32")  # Ensure float32
                data = np.nan_to_num(data, nan=-1, posinf=-1, neginf=-1)  # Replace invalid values
                scaled_data = ((data - data.min()) / (data.max() - data.min()) * 255).astype(np.uint8)
                Image.fromarray(scaled_data).save(png_path)
            else:
                # Multi-band data (e.g., RGB imagery)
                data = src.read([1, 2, 3]).astype("uint8")  # Ensure uint8
                data = np.moveaxis(data, 0, -1)  # Rearrange dimensions to (height, width, channels)
                Image.fromarray(data).save(png_path)

        print(f"PNG file saved at: {png_path}")

