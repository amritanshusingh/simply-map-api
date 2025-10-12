# Use same base image as working Flask app
FROM python:3.10-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app

# Install system dependencies for geospatial libraries, MPI, and TauDEM requirements
RUN apt-get update && apt-get install -y \
	python3-pip gdal-bin libgdal-dev python3-dev build-essential \
	openmpi-bin openmpi-common libopenmpi-dev \
	cmake git wget curl \
	&& rm -rf /var/lib/apt/lists/* \
	&& apt-get remove -y python3-jsonschema || true

# Build and install TauDEM from source
RUN cd /tmp && \
	git clone https://github.com/dtarb/TauDEM.git && \
	cd TauDEM && \
	mkdir build && cd build && \
	cmake -DCMAKE_INSTALL_PREFIX=/usr/local .. && \
	make -j$(nproc) && \
	make install && \
	ln -s /usr/local/taudem/* /usr/local/bin/ && \
	ls -la /usr/local/bin/ | head -20 && \
	which pitremove && \
	cd / && rm -rf /tmp/TauDEM

# Update library path and make TauDEM binaries available globally
ENV LD_LIBRARY_PATH=/usr/local/lib:$LD_LIBRARY_PATH
ENV PATH=/usr/local/bin:/usr/local/taudem:$PATH

# Set environment variables for GDAL
ENV CPLUS_INCLUDE_PATH=/usr/include/gdal
ENV C_INCLUDE_PATH=/usr/include/gdal
ENV GDAL_DATA=/usr/share/gdal
ENV GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR
ENV GDAL_MAX_DATASET_POOL_SIZE=512
ENV CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif,.tiff,.vrt,.ovr
ENV GDAL_CACHEMAX=512

# Install Python dependencies (cache this layer)
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# Pre-install and initialize WhiteboxTools to avoid timeout issues
RUN python3 -c "import whitebox; wbt = whitebox.WhiteboxTools(); print('WhiteboxTools initialized successfully')"

# Copy app code (only triggers rebuild if code changes)
COPY . .

# Create required directories
RUN mkdir -p processed uploads outputs

EXPOSE 8000
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "--workers", "4", "--timeout", "300"]