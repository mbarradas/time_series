import os
import json
import calendar
import pandas as pd
from openpyxl.chart import LineChart, Reference
from flask import Flask, request, jsonify, render_template, send_file
from werkzeug.utils import secure_filename
from forecasting import run_forecast, run_exploration
import io

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB limit

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'json'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/forecast', methods=['POST'])
def forecast():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if not file or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type. Allowed: csv, xlsx, json'}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    model_names = request.form.getlist('models[]')
    if not model_names:
        model_names = ['prophet'] # Fallback
    time_column = request.form.get('time_column', 'date')
    value_column = request.form.get('value_column', 'value')
    covariates = request.form.getlist('covariate_columns[]')
    forecast_horizon = int(request.form.get('forecast_horizon', 30))
    run_backtest = request.form.get('run_backtest') == 'on'
    auto_tune = request.form.get('auto_tune') == 'on'

    hyperparameters = {
        'arima_pdq': request.form.get('arima_pdq', ''),
        'prophet_seasonality': request.form.get('prophet_seasonality', 'additive'),
        'lgbm_lags': request.form.get('lgbm_lags', '15'),
        'nbeats_epochs': request.form.get('nbeats_epochs', '10')
    }

    try:
        # Load dataset
        if filename.endswith('.csv'):
            df = pd.read_csv(filepath)
        elif filename.endswith('.xlsx'):
            df = pd.read_excel(filepath)
        elif filename.endswith('.json'):
            df = pd.read_json(filepath)
        
        # Validation
        if time_column not in df.columns or value_column not in df.columns:
            return jsonify({'error': f'Columns {time_column} and/or {value_column} not found in the uploaded file.'}), 400
            
        # Run forecast
        result = run_forecast(
            df=df,
            time_column=time_column,
            value_column=value_column,
            covariates=covariates,
            model_names=model_names,
            horizon=forecast_horizon,
            hyperparameters=hyperparameters,
            run_backtest=run_backtest,
            auto_tune=auto_tune
        )
        
        return jsonify(result), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500
    finally:
        # Clean up the file after processing
        if os.path.exists(filepath):
            os.remove(filepath)

@app.route('/explore', methods=['POST'])
def explore():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if not file or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type. Allowed: csv, xlsx, json'}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    time_column = request.form.get('time_column', 'date')
    value_column = request.form.get('value_column', 'value')

    try:
        # Load dataset
        if filename.endswith('.csv'):
            df = pd.read_csv(filepath)
        elif filename.endswith('.xlsx'):
            df = pd.read_excel(filepath)
        elif filename.endswith('.json'):
            df = pd.read_json(filepath)
        
        # Validation
        if time_column not in df.columns or value_column not in df.columns:
            return jsonify({'error': f'Columns {time_column} and/or {value_column} not found in the uploaded file.'}), 400
            
        # Run exploration
        result = run_exploration(
            df=df,
            time_column=time_column,
            value_column=value_column
        )
        
        return jsonify(result), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500
    finally:
        # Clean up the file after processing
        if os.path.exists(filepath):
            os.remove(filepath)

@app.route('/preview_columns', methods=['POST'])
def preview_columns():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if not file or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type. Allowed: csv, xlsx, json'}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    try:
        if filename.endswith('.csv'):
            df = pd.read_csv(filepath, nrows=1)
            columns = df.columns.tolist()
        elif filename.endswith('.xlsx'):
            df = pd.read_excel(filepath, nrows=1)
            columns = df.columns.tolist()
        elif filename.endswith('.json'):
            df = pd.read_json(filepath)
            columns = df.columns.tolist() if not df.empty else []
            
        return jsonify({'columns': columns}), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500
    finally:
        if os.path.exists(filepath):
            os.remove(filepath)

@app.route('/export', methods=['POST'])
def export_excel():
    """
    Accepts JSON containing {'forecasts': {...}, ...} and returns an Excel file.
    Each model gets its own worksheet.
    """
    try:
        if request.is_json:
            data = request.json
        else:
            data_str = request.form.get('data')
            if not data_str:
                return jsonify({"error": "No forecast data provided"}), 400
            data = json.loads(data_str)

        if not data or 'forecasts' not in data:
            return jsonify({"error": "No forecast data provided"}), 400

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            
            historical = data.get('historical', {})
            hist_times = historical.get('time', [])
            hist_values = historical.get('values', [])
            
            summary_data = []

            for model_name, fdata in data['forecasts'].items():
                fcst_times = fdata.get('time', [])
                fcst_values = fdata.get('values', [])
                
                # Combine historical and forecast for the pivot table
                times = hist_times + fcst_times
                values = hist_values + fcst_values
                types = ['Historical'] * len(hist_times) + ['Forecast'] * len(fcst_times)
                
                df = pd.DataFrame({'Time': pd.to_datetime(times), 'Value': values, 'Type': types})
                df = df.dropna(subset=['Time'])
                
                df['Year'] = df['Time'].dt.year
                df['Month'] = df['Time'].dt.month
                
                # Extract Forecast totals by Year for the Summary Sheet
                fcst_df = df[df['Type'] == 'Forecast']
                yearly_totals = fcst_df.groupby('Year')['Value'].sum().to_dict()
                
                model_metrics = data.get('metrics', {}).get(model_name, {})
                mape = model_metrics.get('mape', 'N/A')
                rmse = model_metrics.get('rmse', 'N/A')
                metrics_dict = {'Model': model_name, 'MAPE (%)': round(mape, 2) if isinstance(mape, (int, float)) else mape, 'RMSE': round(rmse, 2) if isinstance(rmse, (int, float)) else rmse}
                
                # Add dynamic yearly columns to the dictionary
                for year, total in yearly_totals.items():
                    metrics_dict[f'Total Forecast ({year})'] = round(total, 0)
                
                summary_data.append(metrics_dict)
                
                # Identify forecast years
                fcst_years = fcst_df['Year'].unique()
                
                # ... [Pivot table generation continues below] ...
                
                # Generate Pivot Table: Month x Year
                pivot_df = pd.pivot_table(df, values='Value', index='Month', columns='Year', aggfunc='sum', fill_value=0)
                
                # Reindex to ensure all months exist
                all_months = list(range(1, 13))
                pivot_df = pivot_df.reindex(all_months, fill_value=0)
                
                # Map months to names
                pivot_df.index = [calendar.month_abbr[m] for m in all_months]
                
                # Update column headers for forecasted years
                new_columns = []
                for year in pivot_df.columns:
                    if year in fcst_years:
                        new_columns.append(f"{year} (FCST)")
                    else:
                        new_columns.append(str(year))
                pivot_df.columns = new_columns
                
                # Sort Years Descending
                pivot_df = pivot_df[pivot_df.columns[::-1]]
                
                # Add Row and Column Totals
                pivot_df['Total'] = pivot_df.sum(axis=1)
                pivot_df.loc['Grand Total'] = pivot_df.sum(axis=0)
                
                # Format specific precision via Pandas (for clean Excel output)
                pivot_df = pivot_df.round(1)
                
                # Insert Month column explicitly
                pivot_df = pivot_df.reset_index().rename(columns={'index': 'Month'})
                
                # Max excel sheet name length is 31 chars
                sheet_name = str(model_name)[:31]
                pivot_df.to_excel(writer, sheet_name=sheet_name, index=False)
                
                # Write raw data for the chart far to the right (starting at col 15 -> 'P')
                raw_df = pd.DataFrame({
                    'Date': pd.to_datetime(times).date,
                    'Historical': [v if t == 'Historical' else None for v, t in zip(values, types)],
                    'Forecast': [v if t == 'Forecast' else None for v, t in zip(values, types)]
                })
                raw_df = raw_df.sort_values('Date')
                # startcol=15 means column index 15 (which is the 16th column, 'P')
                raw_df.to_excel(writer, sheet_name=sheet_name, startcol=15, index=False)
                
                # Access the openpyxl worksheet
                worksheet = writer.sheets[sheet_name]
                
                # Create a Line Chart
                chart = LineChart()
                chart.title = f"{model_name} Forecast Trend"
                chart.y_axis.title = "Value"
                chart.x_axis.title = "Date"
                
                max_row = len(raw_df) + 1
                
                # Add Historical series (col 17 -> 'Q')
                hist_data = Reference(worksheet, min_col=17, min_row=1, max_row=max_row)
                chart.add_data(hist_data, titles_from_data=True)
                
                # Add Forecast series (col 18 -> 'R')
                fcst_data = Reference(worksheet, min_col=18, min_row=1, max_row=max_row)
                chart.add_data(fcst_data, titles_from_data=True)
                
                # Set categories (X-axis dates, col 16 -> 'P')
                dates = Reference(worksheet, min_col=16, min_row=2, max_row=max_row)
                chart.set_categories(dates)
                
                chart.width = 18
                chart.height = 10
                
                # Add chart to the sheet below the pivot table (e.g. A20)
                worksheet.add_chart(chart, "A20")
                
            # Write the Summary Dataframe to the very first sheet
            if summary_data:
                summary_df = pd.DataFrame(summary_data)
                # Fill NaNs with blanks for cleaner viewing in case models have different forecast year spans
                summary_df.fillna('', inplace=True)
                
                # Write to generic Summary sheet
                summary_df.to_excel(writer, sheet_name='Summary', index=False)

                # Move 'Summary' sheet to be the first sheet
                workbook = writer.book
                active_sheet = workbook['Summary']
                workbook._sheets.remove(active_sheet)
                workbook._sheets.insert(0, active_sheet)
                workbook.active = 0
                
        output.seek(0)
        
        export_filename = data.get('original_filename', 'time_series_forecast.xlsx')
        
        response = send_file(
            output,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=export_filename
        )
        
        # Explicitly expose the Content-Disposition header so Javascript's Fetch API can read it
        response.headers['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Failed to generate Excel: {str(e)}"}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
