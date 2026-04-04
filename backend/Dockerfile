# Use an official lightweight Python image.
# Debian slim is chosen for better compatibility with C++ libraries that XGBoost needs.
FROM python:3.9-slim-bullseye

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system dependencies required by XGBoost (libgomp1 for OpenMP)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

    
# Create and set working directory
WORKDIR /app

# Copy the entire project root contents into /app
# This ensures that both backend/ and model_artifacts/ are available in the container.
# The .dockerignore file will filter out heavy/unnecessary files.
COPY . /app/

# Switch to the backend directory where requirements are located
WORKDIR /app/backend

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Expose the port the app runs on
EXPOSE 8000

# Start the application using Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
