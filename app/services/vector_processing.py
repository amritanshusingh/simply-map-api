import geopandas as gpd
import pandas as pd
import os
import zipfile
import json
import rasterio
from rasterio.transform import Affine
from shapely.geometry import Polygon, MultiPolygon, LineString, MultiLineString, Point


class VectorProcessing:
    def __init__(self, processed_folder):
        self.processed_folder = processed_folder

    def perform_buffer(self, input_file, buffer_distance):
        """
        Perform buffer operation on a KML or GeoJSON file and return the buffered KML file.
        """
        print(f"Performing buffer on: {input_file} with distance: {buffer_distance}")

        # Determine the file type (KML or GeoJSON)
        file_extension = os.path.splitext(input_file)[1].lower()

        # Read the input file
        gdf = gpd.read_file(input_file)

        # Save the original CRS
        original_crs = gdf.crs

        # Convert to a suitable CRS for buffering (e.g., UTM)
        gdf = gdf.to_crs(gdf.estimate_utm_crs())

        # Perform the buffer operation
        gdf['geometry'] = gdf.geometry.buffer(buffer_distance)

        # Reconvert to the original CRS (EPSG:4326)
        gdf = gdf.to_crs(original_crs)

        # Save the buffered file as KML
        buffered_kml = os.path.join(self.processed_folder, "buffered_output.kml")
        gdf.to_file(buffered_kml, driver="KML")

        print(f"Buffered file saved to: {buffered_kml}")
        return buffered_kml

    def extract_zip(zip_path):
        """Extract a ZIP file and return the directory containing the extracted files."""
        extract_dir = zip_path.replace('.zip', '')
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_dir)
        os.remove(zip_path)  # Remove the ZIP file after extraction
        return extract_dir

    def convert_shapefile_to_geojson(shapefile_dir):
        """Convert a Shapefile to GeoJSON."""
        for file in os.listdir(shapefile_dir):
            if file.endswith('.shp'):
                shapefile_path = os.path.join(shapefile_dir, file)
                gdf = gpd.read_file(shapefile_path)
                geojson_path = shapefile_path.replace('.shp', '.geojson')
                gdf.to_file(geojson_path, driver='GeoJSON')
                return geojson_path
        raise Exception("No .shp file found in the uploaded ZIP")

    def perform_clip(self, input_file, clip_file, output_format="KML"):
        """
        Perform clip operation on a KML or GeoJSON file and return the clipped file.
        """
        print(f"Clipping {input_file} with {clip_file}")

        # Read the input and clip files
        input_gdf = gpd.read_file(input_file)
        clip_gdf = gpd.read_file(clip_file)

        # Save the original CRS of the input file
        original_crs = input_gdf.crs

        # Convert both files to a common CRS for clipping
        input_gdf = input_gdf.to_crs(clip_gdf.crs)

        # Perform the clip operation
        clipped_gdf = gpd.overlay(input_gdf, clip_gdf, how='intersection')

        # Reconvert to the original CRS (EPSG:4326)
        clipped_gdf = clipped_gdf.to_crs(original_crs)

        # Save the clipped file in the specified format
        if output_format.upper() == "KML":
            clipped_file = os.path.join(self.processed_folder, "clipped_output.kml")
            clipped_gdf.to_file(clipped_file, driver="KML")
        elif output_format.upper() == "GEOJSON":
            clipped_file = os.path.join(self.processed_folder, "clipped_output.geojson")
            clipped_gdf.to_file(clipped_file, driver="GeoJSON")
        else:
            raise ValueError("Unsupported output format. Use 'KML' or 'GeoJSON'.")

        print(f"Clipped file saved to: {clipped_file}")
        return clipped_file
    
    def perform_minus(self, input_file, boundary_file, output_format="KML"):
        """
        Perform minus (difference) operation on a KML or GeoJSON file and return the result file.
        """
        print(f"Performing minus operation on: {input_file} using boundary: {boundary_file}")

        # Read the input and boundary files
        input_gdf = gpd.read_file(input_file)
        boundary_gdf = gpd.read_file(boundary_file)

        # Save the original CRS of the input file
        original_crs = input_gdf.crs

        # Convert both files to a common CRS for processing
        input_gdf = input_gdf.to_crs(boundary_gdf.crs)

        # Perform the minus (difference) operation
        minus_gdf = gpd.overlay(input_gdf, boundary_gdf, how='difference')

        # Reconvert to the original CRS (EPSG:4326)
        minus_gdf = minus_gdf.to_crs(original_crs)

        # Save the result file in the specified format
        if output_format.upper() == "KML":
            result_file = os.path.join(self.processed_folder, "minus_output.kml")
            minus_gdf.to_file(result_file, driver="KML")
        elif output_format.upper() == "GEOJSON":
            result_file = os.path.join(self.processed_folder, "minus_output.geojson")
            minus_gdf.to_file(result_file, driver="GeoJSON")
        else:
            raise ValueError("Unsupported output format. Use 'KML' or 'GeoJSON'.")

        print(f"Minus operation result saved to: {result_file}")
        return result_file

    def perform_count(self, feature_layer, boundary_layer):
        """
        Count the number of features in a feature layer that fall within a boundary layer.
        """
        print(f"Counting features in {feature_layer} within {boundary_layer}")

        
        # Load the feature and boundary layers
        feature_gdf = gpd.read_file(feature_layer)
        boundary_gdf = gpd.read_file(boundary_layer)

        # Ensure both layers have a defined CRS
        if feature_gdf.crs is None or boundary_gdf.crs is None:
            raise ValueError("One or both layers do not have a defined CRS.")

        # Reproject the boundary layer to match the feature layer CRS
        boundary_gdf = boundary_gdf.to_crs(feature_gdf.crs)

        # Perform spatial join to count features inside the boundary
        feature_count = 0
        for _, boundary in boundary_gdf.iterrows():
            features_within = feature_gdf[feature_gdf.geometry.within(boundary.geometry)]
            feature_count += len(features_within)

        print(f"Feature count: {feature_count}")
        return feature_count

    def generate_polygon_grid(self, boundary_gdf, grid_length, grid_width, start_x, start_y):
        """
        Generate a grid of polygons over the boundary layer.
        """
        from shapely.geometry import box

        # Get the bounds of the boundary layer
        bounds = boundary_gdf.total_bounds  # [minx, miny, maxx, maxy]
        minx, miny, maxx, maxy = bounds

        # Create grid polygons
        grid_polygons = []
        x = start_x
        while x < maxx:
            y = start_y
            while y > miny:
                grid_polygons.append(box(x, y - grid_width, x + grid_length, y))
                y -= grid_width
            x += grid_length

        # Create a GeoDataFrame for the grid
        grid_gdf = gpd.GeoDataFrame({'geometry': grid_polygons}, crs=boundary_gdf.crs)
        return grid_gdf

    def generate_point_grid(self, boundary_gdf, grid_length, grid_width, start_x, start_y):
        """
        Generate a grid of points over the boundary layer.
        """
        from shapely.geometry import Point

        # Get the bounds of the boundary layer
        bounds = boundary_gdf.total_bounds  # [minx, miny, maxx, maxy]
        minx, miny, maxx, maxy = bounds

        # Create grid points
        grid_points = []
        x = start_x
        while x < maxx:
            y = start_y
            while y > miny:
                grid_points.append(Point(x, y))
                y -= grid_width
            x += grid_length

        # Create a GeoDataFrame for the grid
        grid_gdf = gpd.GeoDataFrame({'geometry': grid_points}, crs=boundary_gdf.crs)
        return grid_gdf
   


    def perform_grid(self, boundary_layer, grid_length, grid_width, grid_start_point='top', download_grid_points=False):
        """
        Generate polygon and point grids clipped to the boundary, save as KML, and optionally export points to Excel.
        Handles both KML and GeoJSON boundary files.
        """
        # Load boundary
        boundary_gdf = gpd.read_file(boundary_layer)
        if boundary_gdf.crs is None:
            raise ValueError("Boundary layer does not have a defined CRS.")

        # Project to suitable CRS for grid generation
        boundary_gdf = boundary_gdf.to_crs(boundary_gdf.estimate_utm_crs())

        # Extract outer boundary
        outer_boundary = boundary_gdf.dissolve()
        #outer_boundary = self.extract_outer_boundary(dissolved_boundary)
        #outer_boundary_gdf = gpd.GeoDataFrame({'geometry': [outer_boundary]}, crs=boundary_gdf.crs)

        # Calculate grid start point
        bounds = outer_boundary.total_bounds
        if grid_start_point == 'top':
            start_x, start_y = bounds[0], bounds[3]
        elif grid_start_point == 'bottom':
            start_x, start_y = bounds[0], bounds[1]
        elif grid_start_point == 'center':
            start_x, start_y = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
        else:
            raise ValueError("Invalid grid start point")

     
        # Generate grids
        polygon_grid_gdf = self.generate_polygon_grid(outer_boundary, grid_length, grid_width, start_x, start_y)
        point_grid_gdf = self.generate_point_grid(outer_boundary, grid_length, grid_width, start_x, start_y)

        # Clip grids to boundary
        clipped_polygon_grid = gpd.overlay(polygon_grid_gdf, outer_boundary, how='intersection')
        clipped_point_grid = gpd.overlay(point_grid_gdf, outer_boundary, how='intersection')

        # Convert to EPSG:4326
        clipped_polygon_grid = clipped_polygon_grid.to_crs(epsg=4326)
        clipped_point_grid = clipped_point_grid.to_crs(epsg=4326)

        # Save outputs
        polygon_grid_kml_path = os.path.join(self.processed_folder, 'polygon_grid.kml')
        point_grid_kml_path = os.path.join(self.processed_folder, 'point_grid.kml')
        clipped_polygon_grid.to_file(polygon_grid_kml_path, driver='KML')
        clipped_point_grid.to_file(point_grid_kml_path, driver='KML')

        excel_file_path = None
        if download_grid_points:
            excel_file_path = os.path.join(self.processed_folder, 'grid_points.xlsx')
            self.save_point_grid_to_excel(clipped_point_grid, excel_file_path)

        return {
            "polygon_grid_kml_path": polygon_grid_kml_path,
            "point_grid_kml_path": point_grid_kml_path,
            "excel_file_path": excel_file_path
        }

    # The following methods should already exist in this class:
    # - extract_outer_boundary
    # - generate_polygon_grid
    # - generate_point_grid
    # - save_point_grid_to_excel

    
    def extract_outer_boundary(self, geometry):
        """
        Extract the outermost boundary (external ring) of a multipolygon or multiline geometry.
        Handles all geometry types.
        """
        if isinstance(geometry, MultiPolygon):
            # Combine all exterior boundaries into a single geometry
            return Polygon(shell=geometry.convex_hull.exterior.coords)
        elif isinstance(geometry, MultiLineString):
            # Combine all lines into a single LineString
            return LineString([coord for line in geometry for coord in line.coords])
        elif isinstance(geometry, Polygon):
            # Return only the exterior boundary of the polygon
            return Polygon(shell=geometry.exterior.coords)
        elif isinstance(geometry, LineString):
            # Return the line as is
            return geometry
        else:
            raise ValueError("Unsupported geometry type for boundary extraction.")

    def save_point_grid_to_excel(self, point_grid_gdf, file_path):
    
        def decimal_to_dms(decimal, is_latitude):
            """
            Convert decimal degrees to DMS format with suffix.
            """
            degrees = int(decimal)
            minutes = int(abs(decimal - degrees) * 60)
            seconds = round(abs(decimal - degrees - minutes / 60) * 3600, 2)
            suffix = 'N' if is_latitude and degrees >= 0 else 'S' if is_latitude else 'E' if degrees >= 0 else 'W'
            return f"{abs(degrees)}°{minutes}'{seconds}\"{suffix}"

        # Extract latitude and longitude from the point grid
        data = []
        for point in point_grid_gdf.geometry:
            lon, lat = point.x, point.y
            lat_dms = decimal_to_dms(lat, is_latitude=True)
            lon_dms = decimal_to_dms(lon, is_latitude=False)
            data.append({'Grid Point No': len(data) + 1, 'Latitude': lat_dms, 'Longitude': lon_dms})

        # Save to Excel
        df = pd.DataFrame(data)
        df.to_excel(file_path, index=False)

    def save_grid_points_to_excel(self, points, file_path):
        
        def decimal_to_dms(decimal, is_latitude):
            """
            Convert decimal degrees to DMS format with suffix.
            """
            degrees = int(decimal)
            minutes = int(abs(decimal - degrees) * 60)
            seconds = round(abs(decimal - degrees - minutes / 60) * 3600, 2)
            suffix = 'N' if is_latitude and degrees >= 0 else 'S' if is_latitude else 'E' if degrees >= 0 else 'W'
            return f"{abs(degrees)}°{minutes}'{seconds}\"{suffix}"

        # Convert points to DMS format
        data = []
        for i, (lon, lat) in enumerate(points, start=1):
            lat_dms = decimal_to_dms(lat, is_latitude=True)
            lon_dms = decimal_to_dms(lon, is_latitude=False)
            data.append({'Grid Point No': i, 'Latitude': lat_dms, 'Longitude': lon_dms})

        # Save to Excel
        df = pd.DataFrame(data)
        df.to_excel(file_path, index=False)

    def perform_union(self, input_file1, input_file2, output_format="KML"):
        """
        Perform union operation on two KML or GeoJSON files and return the result file.
        """
        print(f"Performing union operation on: {input_file1} and {input_file2}")

        # Read the input files
        gdf1 = gpd.read_file(input_file1)
        gdf2 = gpd.read_file(input_file2)

        # Ensure both layers have a defined CRS
        if gdf1.crs is None or gdf2.crs is None:
            raise ValueError("One or both input files do not have a defined CRS.")

        # Reproject both files to a common CRS
        gdf2 = gdf2.to_crs(gdf1.crs)

        # Perform the union operation
        union_gdf = gpd.overlay(gdf1, gdf2, how='union')

        # Reconvert to EPSG:4326 (WGS84)
        union_gdf = union_gdf.to_crs(epsg=4326)

        # Save the result file in the specified format
        if output_format.upper() == "KML":
            result_file = os.path.join(self.processed_folder, "union_output.kml")
            union_gdf.to_file(result_file, driver="KML")
        elif output_format.upper() == "GEOJSON":
            result_file = os.path.join(self.processed_folder, "union_output.geojson")
            union_gdf.to_file(result_file, driver="GeoJSON")
        else:
            raise ValueError("Unsupported output format. Use 'KML' or 'GeoJSON'.")

        print(f"Union operation result saved to: {result_file}")
        return result_file
    
    def perform_intersection(self, input_file1, input_file2, output_format="KML"):
        """
        Perform intersection operation on two KML or GeoJSON files and return the result file.
        """
        print(f"Performing intersection operation on: {input_file1} and {input_file2}")

        # Read the input files
        gdf1 = gpd.read_file(input_file1)
        gdf2 = gpd.read_file(input_file2)

        # Ensure both layers have a defined CRS
        if gdf1.crs is None or gdf2.crs is None:
            raise ValueError("One or both input files do not have a defined CRS.")

        # Reproject both files to a common CRS
        gdf2 = gdf2.to_crs(gdf1.crs)

        # Perform the intersection operation
        intersection_gdf = gpd.overlay(gdf1, gdf2, how='intersection')

        # Reconvert to EPSG:4326 (WGS84)
        intersection_gdf = intersection_gdf.to_crs(epsg=4326)

        # Save the result file in the specified format
        if output_format.upper() == "KML":
            result_file = os.path.join(self.processed_folder, "intersection_output.kml")
            intersection_gdf.to_file(result_file, driver="KML")
        elif output_format.upper() == "GEOJSON":
            result_file = os.path.join(self.processed_folder, "intersection_output.geojson")
            intersection_gdf.to_file(result_file, driver="GeoJSON")
        else:
            raise ValueError("Unsupported output format. Use 'KML' or 'GeoJSON'.")

        print(f"Intersection operation result saved to: {result_file}")
        return result_file

    def perform_extract_gps_points(self, input_file):
        """
        Extract GPS points from a KML or GeoJSON file, save them to an Excel file, and return a KML file.
        """
        print(f"Extracting GPS points from: {input_file}")

        # Read the input file
        gdf = gpd.read_file(input_file)

        # Ensure the file has a defined CRS
        if gdf.crs is None:
            raise ValueError("Input file does not have a defined CRS.")

        # Convert to EPSG:4326 (WGS84) if not already in that CRS
        if gdf.crs.to_epsg() != 4326:
            print("Reprojecting to EPSG:4326 (WGS84)...")
            gdf = gdf.to_crs(epsg=4326)

        # Extract GPS points
        gps_points = []
        point_geometries = []
        for geom in gdf.geometry:
            if geom.geom_type == 'Point':
                gps_points.append((geom.x, geom.y))
                point_geometries.append(geom)
            elif geom.geom_type in ['LineString', 'Polygon']:
                for coord in geom.coords:
                    gps_points.append((coord[0], coord[1]))
                    point_geometries.append(Point(coord))
            elif geom.geom_type in ['MultiLineString', 'MultiPolygon']:
                for part in geom:
                    for coord in part.coords:
                        gps_points.append((coord[0], coord[1]))
                        point_geometries.append(Point(coord))
            else:
                raise ValueError(f"Unsupported geometry type: {geom.geom_type}")

        # Save GPS points to an Excel file
        excel_file_path = os.path.join(self.processed_folder, "gps_points.xlsx")
        self.save_gps_points_to_excel(gps_points, excel_file_path)

        # Save GPS points to a KML file
        points_gdf = gpd.GeoDataFrame({'geometry': point_geometries}, crs="EPSG:4326")
        kml_file_path = os.path.join(self.processed_folder, "gps_points.kml")
        points_gdf.to_file(kml_file_path, driver="KML")

        print(f"GPS points saved to: {excel_file_path} and {kml_file_path}")
        return kml_file_path, excel_file_path

    def save_gps_points_to_excel(self, gps_points, file_path):
        """
        Save GPS points to an Excel file in DMS (Degrees, Minutes, Seconds) format.
        """
        def decimal_to_dms(decimal, is_latitude):
            """
            Convert decimal degrees to DMS format with suffix.
            """
            degrees = int(decimal)
            minutes = int(abs(decimal - degrees) * 60)
            seconds = round(abs(decimal - degrees - minutes / 60) * 3600, 2)
            suffix = 'N' if is_latitude and degrees >= 0 else 'S' if is_latitude else 'E' if degrees >= 0 else 'W'
            return f"{abs(degrees)}°{minutes}'{seconds}\"{suffix}"

        # Convert GPS points to DMS format
        data = []
        for i, (lon, lat) in enumerate(gps_points, start=1):
            lat_dms = decimal_to_dms(lat, is_latitude=True)
            lon_dms = decimal_to_dms(lon, is_latitude=False)
            data.append({'Point No': i, 'Latitude': lat_dms, 'Longitude': lon_dms})

        # Save to Excel
        df = pd.DataFrame(data)
        df.to_excel(file_path, index=False)



    def compare_georeferencing(input_tiff_path, output_png_path):
        """
        Compare the georeferencing data (CRS and transform) of the input TIFF and output PNG.
        """
        # Check if the CRS metadata file exists for the PNG
        output_crs_metadata_path = os.path.splitext(output_png_path)[0] + ".json"
        if not os.path.exists(output_crs_metadata_path):
            return {"error": "CRS metadata file for PNG is missing."}

        # Check if the world file exists for the PNG
        output_world_file_path = os.path.splitext(output_png_path)[0] + ".wld"
        if not os.path.exists(output_world_file_path):
            return {"error": "World file for PNG is missing."}

        # Read the CRS and transform of the input TIFF
        with rasterio.open(input_tiff_path) as src:
            tiff_crs = src.crs
            tiff_transform = src.transform

        # Read the CRS of the output PNG from the .json file
        with open(output_crs_metadata_path, 'r') as crs_file:
            png_crs_data = json.load(crs_file)
            png_crs = rasterio.crs.CRS.from_string(png_crs_data["crs"])

        # Read the transform of the output PNG from the .wld file
        with open(output_world_file_path, 'r') as wld_file:
            wld_lines = wld_file.readlines()
            png_transform = Affine(
                float(wld_lines[0]),  # Pixel size in the x-direction
                float(wld_lines[1]),  # Rotation term (usually 0)
                float(wld_lines[4]),  # X-coordinate of the upper-left corner
                float(wld_lines[3]),  # Rotation term (usually 0)
                float(wld_lines[5]),  # Pixel size in the y-direction (negative)
                float(wld_lines[2])   # Y-coordinate of the upper-left corner
            )

        # Compare CRS
        crs_match = tiff_crs == png_crs

        # Compare Transform
        transform_match = tiff_transform == png_transform

        return {
            "crs_match": crs_match,
            "transform_match": transform_match,
            "tiff_crs": tiff_crs.to_string(),
            "png_crs": png_crs.to_string(),
            "tiff_transform": str(tiff_transform),
            "png_transform": str(png_transform)
        }


