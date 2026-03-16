# Forecast.ai Time-Series Dashboard

A dynamic Flask-based web application for advanced time-series analysis and forecasting. Provides a sleek, glassmorphic UI integrated with Darts modeling to run Prophet, ARIMA, and Exponential Smoothing directly from uploaded datasets.

## Features
- **Multiple Data Formats:** Supports `.csv`, `.xlsx`, and `.json` file uploads.
- **Model Selection:** Choose from Prophet, ARIMA, or Exponential Smoothing models via the Darts library.
- **Interactive Visualizations:** Renders historical data alongside future predictions seamlessly using Plotly.js.
- **Metrics Tracking:** Logs runs and evaluation metrics using MLflow and displays them on the frontend (MAPE, RMSE).
- **Stunning UI:** Glassmorphism aesthetics with dynamic background rendering.

## Setup Instructions

### Environment Setup
1. Create a virtual environment using Python 3.12:
   ```bash
   python -m venv venv
   source venv/bin/activate
   ```
2. Install the required dependencies (pandas, openpyxl, flask, werkzeug, mlflow, processpath, prophet, darts, etc.).

### Project Structure
- `app.py`: The main Flask server logic. Handling routing and file uploads.
- `forecasting.py`: The modeling engine. Configures the Darts `TimeSeries` abstraction and manages MLflow execution.
- `generate_dataset.py`: Utility script used to generate dummy data `.csv`, `.xlsx`, and `.json` instances modeling sine waves with noise for testing.
- `templates/` & `static/`: Contains HTML, Vanilla CSS, and JS logic mapping data onto the visual interface.

### Running the Application
To run the server locally on port 5000:
```bash
python app.py
```

Or, run in production with `gunicorn`:
```bash
gunicorn app:app
```

Navigate to `http://127.0.0.1:5000` to upload a dataset and generate forecasts.
