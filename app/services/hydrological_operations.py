import os
import subprocess
import rasterio
import numpy  as np
from app.services.utils import Utils  # Import the Utils class

class HydrologicalOperations:
    def __init__(self, processed_folder):
        self.processed_folder = processed_folder
        self.utils = Utils(processed_folder)

    def get_filled_dem(self, dem_path):
        print("Filling DEM using TauDEM...")
        filled_dem_path = os.path.join(self.processed_folder, "filled_dem.tif")

        # Run TauDEM command
        subprocess.run(["mpiexec", "--allow-run-as-root", "-n", "4", "pitremove", "-z", dem_path, "-fel", filled_dem_path], check=True)

        # Handle NoData values
        self.utils.handle_nodata(filled_dem_path)

        print(f"Filled DEM saved to: {filled_dem_path}")
        return filled_dem_path

    def get_flow_direction(self, filled_dem_path):
        print("Calculating Flow Direction using TauDEM...")
        flow_dir_path = os.path.join(self.processed_folder, "flow_dir.tif")

        # Run TauDEM command
        subprocess.run(["mpiexec", "--allow-run-as-root", "-n", "4", "d8flowdir", "-fel", filled_dem_path, "-p", flow_dir_path], check=True)

        # Handle NoData values
        self.utils.handle_nodata(flow_dir_path)

        print(f"Flow Direction raster saved to: {flow_dir_path}")
        return flow_dir_path

    

    def get_flow_accumulation(self, flow_dir_path):
        print("Calculating Flow Accumulation using TauDEM...")
        flow_acc_path = os.path.join(self.processed_folder, "flow_acc.tif")

        # Run TauDEM command
        subprocess.run(["mpiexec", "--allow-run-as-root", "-n", "4", "aread8", "-p", flow_dir_path, "-ad8", flow_acc_path], check=True)

        # Handle NoData values
        #self.utils.handle_nodata(flow_acc_path)

        print(f"Flow Accumulation raster saved to: {flow_acc_path}")
        return flow_acc_path
    
    def get_dist2streams(self, flow_dir_path, stream_raster_path):
        print("Calculating Distance to Streams using TauDEM...")
        dist2strms_path = os.path.join(self.processed_folder, "dist2strms.tif")
        
        # Run TauDEM command
        subprocess.run(["mpiexec", "--allow-run-as-root", "-n", "4", "d8hdisttostrm", "-p", flow_dir_path, "-src", stream_raster_path, "-dist", dist2strms_path], check=True)

        #Handle NoData values
        self.utils.handle_nodata(dist2strms_path)

        print(f"Distance to Streams raster saved to: {dist2strms_path}")
        return dist2strms_path

    def get_stream_raster(self, flow_acc_path, threshold=20):
        """
        Generate a stream raster using TauDEM's threshold command.
        """
        print("Generating Stream Raster using TauDEM...")
        stream_raster_path = os.path.join(self.processed_folder, "stream_raster.tif")

        # Debugging: Check the input flow accumulation raster
        with rasterio.open(flow_acc_path) as src:
            flow_acc = src.read(1)
            print(f"Flow Accumulation Raster Stats - Min: {flow_acc.min()}, Max: {flow_acc.max()}, Mean: {flow_acc.mean()}")

        # Run TauDEM threshold command
        try:
            subprocess.run([
                "mpiexec", "--allow-run-as-root", "-n", "4", "threshold",
                "-ssa", flow_acc_path,
                "-src", stream_raster_path,
                "-thresh", str(threshold)
            ], check=True)
        except subprocess.CalledProcessError as e:
            print(f"Error running TauDEM threshold command: {e}")
            raise

        # Handle NoData values
        self.utils.handle_nodata(flow_acc_path)

        # Debugging: Check the output stream raster
        with rasterio.open(stream_raster_path) as src:
            stream_raster = src.read(1)
            print(f"Stream Raster Stats - Min: {stream_raster.min()}, Max: {stream_raster.max()}, Mean: {stream_raster.mean()}")

        print(f"Stream Raster saved to: {stream_raster_path}")
        return stream_raster_path

    def get_strahler_network(self, filled_dem_path, flow_acc_path, flow_dir_path, stream_raster_path):
        print("Generating Strahler Network using TauDEM...")
        strahler_raster_path = os.path.join(self.processed_folder, "strahler_raster.tif")
        demtree_path = os.path.join(self.processed_folder, "demtree.txt")
        demcoord_path = os.path.join(self.processed_folder, "demcoord.txt")
        strahler_vector_path = os.path.join(self.processed_folder, "strahler_vector.shp")
        sub_basin_path = os.path.join(self.processed_folder, "sub_basin.tif")

        # Run TauDEM command
        subprocess.run([
            "mpiexec", "--allow-run-as-root", "-n", "4", "streamnet",
            "-fel", filled_dem_path,
            "-p", flow_dir_path,
            "-ad8", flow_acc_path,
            "-src", stream_raster_path,
            "-ord", strahler_raster_path,
            "-tree", demtree_path,
            "-coord", demcoord_path,
            "-net", strahler_vector_path,
            "-w", sub_basin_path
        ], check=True)

        # Handle NoData values
        self.utils.handle_nodata(strahler_raster_path)
        self.utils.handle_nodata(sub_basin_path)
        self.utils.normalize_raster(sub_basin_path)

        print("Strahler Network generated.")
        return {
            "strahler_raster_path": strahler_raster_path,
            "demtree_path": demtree_path,
            "demcoord_path": demcoord_path,
            "strahler_vector_path": strahler_vector_path,
            "sub_basin_path": sub_basin_path
        }

    def get_twi(self, slope_path, flow_acc_path):
        print("Calculating TWI...")
        twi_path = os.path.join(self.processed_folder, "twi.tif")

        #align slope raster according to flow acc
        self.utils.align_raster(slope_path, flow_acc_path)

        # Step 2: Handle NoData values in input rasters
        self.utils.handle_nodata(slope_path, fill_value=0.001)  # Replace NoData in slope raster
        self.utils.handle_nodata(flow_acc_path, fill_value=0)   # Replace NoData in flow accumulation raster

     

        #Calculate TWI manually
        print("Calculating TWI...")
        with rasterio.open(slope_path) as slope_src, rasterio.open(flow_acc_path) as flow_acc_src:
            slope = slope_src.read(1)
            flow_acc = flow_acc_src.read(1)

            # Avoid division by zero
            slope[slope == 0] = 0.001
            twi = np.log(flow_acc / np.tan(np.radians(slope)))

            # Save TWI as GeoTIFF
            profile = slope_src.profile
            profile.update(dtype=rasterio.float32, count=1)
            with rasterio.open(twi_path, "w", **profile) as dst:
                dst.write(twi.astype(rasterio.float32), 1)

        # Handle NoData values for TWI
        self.utils.handle_nodata(twi_path)

        # Step 7: Clamp SPI values to ensure valid output
        print("Clamping SPI values to ensure valid output...")
        with rasterio.open(twi_path, "r+") as src:
            twi = src.read(1)

            # Replace invalid values with 0
            twi[twi < 0] = 0  # Ensure SPI is non-negative
            twi[np.isinf(twi)] = 0  # Replace infinite values with 0
            twi[np.isnan(twi)] = 0  # Replace NaN values with 0

            # Write the corrected SPI raster back to the file
            src.write(twi, 1)
        

        print(f"TWI raster saved to: {twi_path}")
        return twi_path

    def get_spi(self, slope_path, flow_acc_path):
        """
        Calculate Stream Power Index (SPI) using WhiteboxTools.
        """
        print("Calculating SPI...")
        spi_path = os.path.join(self.processed_folder, "spi.tif")
        

        # Step 1: Align slope raster to match flow accumulation raster
        self.utils.align_raster(slope_path, flow_acc_path)

        # Step 2: Handle NoData values in input rasters
        self.utils.handle_nodata(slope_path, fill_value=0.001)  # Replace NoData in slope raster
        self.utils.handle_nodata(flow_acc_path, fill_value=0)   # Replace NoData in flow accumulation raster

        #Calculate TWI manually
        print("Calculating SPI...")
        with rasterio.open(slope_path) as slope_src, rasterio.open(flow_acc_path) as flow_acc_src:
            slope = slope_src.read(1)
            flow_acc = flow_acc_src.read(1)

            # Avoid division by zero
            slope[slope == 0] = 0.001
            spi = flow_acc * np.tan(np.radians(slope))

            # Save SP as GeoTIFF
            profile = slope_src.profile
            profile.update(dtype=rasterio.float32, count=1)
            with rasterio.open(spi_path, "w", **profile) as dst:
                dst.write(spi.astype(rasterio.float32), 1)

        # Handle NoData values for SPI
        self.utils.handle_nodata(spi_path)

        # Step 7: Clamp SPI values to ensure valid output
        print("Clamping SPI values to ensure valid output...")
        with rasterio.open(spi_path, "r+") as src:
            spi = src.read(1)

            # Replace invalid values with 0
            spi[spi < 0] = 0  # Ensure SPI is non-negative
            spi[np.isinf(spi)] = 0  # Replace infinite values with 0
            spi[np.isnan(spi)] = 0  # Replace NaN values with 0

            # Write the corrected SPI raster back to the file
            src.write(spi, 1)

        # Debugging: Check the output SPI raster
        with rasterio.open(spi_path) as src:
            spi = src.read(1)
            print(f"SPI Raster Stats - Min: {spi.min()}, Max: {spi.max()}, Mean: {spi.mean()}")

        print(f"SPI raster saved to: {spi_path}")
        return spi_path

    def get_curvature(self, dem_path):
        import os
        from whitebox.whitebox_tools import WhiteboxTools

        profile_curvature_path = os.path.join(self.processed_folder, "crv_profile_curvature.tif")
        plan_curvature_path = os.path.join(self.processed_folder, "crv_plan_curvature.tif")

        # Convert paths to absolute paths with forward slashes
        dem_path = os.path.abspath(dem_path).replace("\\", "/")
        profile_curvature_path = os.path.abspath(profile_curvature_path).replace("\\", "/")
        plan_curvature_path = os.path.abspath(plan_curvature_path).replace("\\", "/")

        
        # Step 1: Initialize WhiteboxTools
        print("Initializing WhiteboxTools...")
        wbt = WhiteboxTools()
        wbt.verbose = True  # Enable verbose output for debugging

        # Step 2: Calculate Profile Curvature
        print("Calculating Profile Curvature...")
        try:
            wbt.profile_curvature(
                dem=dem_path,
                output=profile_curvature_path
            )
        except Exception as e:
            print(f"Error running Profile Curvature: {e}")
            raise
        if not os.path.exists(profile_curvature_path):
            raise FileNotFoundError(f"Profile Curvature output not generated: {profile_curvature_path}")
        print(f"Profile Curvature raster saved to: {profile_curvature_path}")

        # Step 3: Calculate Plan Curvature
        print("Calculating Plan Curvature...")
        try:
            wbt.plan_curvature(
                dem=dem_path,
                output=plan_curvature_path
            )
        except Exception as e:
            print(f"Error running Plan Curvature: {e}")
            raise
        if not os.path.exists(plan_curvature_path):
            raise FileNotFoundError(f"Plan Curvature output not generated: {plan_curvature_path}")
        print(f"Plan Curvature raster saved to: {plan_curvature_path}")

        return {
            "profile_curvature_path": profile_curvature_path,
            "plan_curvature_path": plan_curvature_path
        }
