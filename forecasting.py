import pandas as pd
import numpy as np
import mlflow
from darts import TimeSeries
from darts.models import Prophet, ARIMA, ExponentialSmoothing, LightGBMModel, NBEATSModel
from darts.metrics import mape, rmse
from statsmodels.tsa.seasonal import seasonal_decompose
from statsmodels.tsa.stattools import acf, pacf
import pmdarima as pm

def run_forecast(df, time_column, value_column, covariates, model_names, horizon, hyperparameters=None, run_backtest=False, auto_tune=False):
    """
    Run the specified forecasting models on the dataframe and log to MLflow.
    Returns the historical data and forecasted data in a format suitable for Plotly.
    """
    if hyperparameters is None:
        hyperparameters = {}
        
    # Ensure time column is datetime
    df[time_column] = pd.to_datetime(df[time_column])
    df = df.sort_values(by=time_column).reset_index(drop=True)
    
    # Handle frequency for Darts TimeSeries
    df = df.set_index(time_column)
    # Infer frequency and resample if necessary to ensure regular frequency
    inferred_freq = pd.infer_freq(df.index)
    if not inferred_freq:
        # Fallback to most common duplicate difference
        diffs = df.index.to_series().diff().value_counts()
        if not diffs.empty:
            inferred_freq = diffs.idxmax()
            df = df.resample(inferred_freq).ffill()
    
    # Force float32 for PyTorch Lightning MPS support
    df[value_column] = df[value_column].astype(np.float32)

    df = df.reset_index()
    series = TimeSeries.from_dataframe(df, time_col=time_column, value_cols=value_column)

    cov_series = None
    if covariates and isinstance(covariates, list) and len(covariates) > 0:
        for cov in covariates:
            df[cov] = df[cov].astype(np.float32)
        cov_series = TimeSeries.from_dataframe(df, time_col=time_column, value_cols=covariates)

    # Split for validation to calculate metrics
    val_len = min(horizon, max(1, len(series) // 5))
    train, val = series[:-val_len], series[-val_len:]

    hist_df = series.to_dataframe().reset_index()
    hist_time = hist_df[time_column].dt.strftime('%Y-%m-%d %H:%M:%S').tolist()
    hist_values = [float(v) for v in hist_df[value_column].values]

    forecasts_data = {}
    metrics_data = {}

    for model_name in model_names:
        try: # Wrap each model's execution in a try-except block
            # Select model
            model_name_lower = model_name.lower().replace("_", " ")
            if model_name_lower == 'prophet':
                smode = hyperparameters.get('prophet_seasonality', 'additive')
                model = Prophet(seasonality_mode=smode if smode in ['additive', 'multiplicative'] else 'additive')
            elif model_name_lower == 'arima':
                if auto_tune:
                    # Auto-tune ARIMA (will find the best pdq automatically)
                    try:
                        # Using pmdarima directly as Darts AutoARIMA wrapper is sometimes slow
                        auto_arima = pm.auto_arima(train.values().flatten(), start_p=1, start_q=1, max_p=5, max_q=5, dynamic=False, error_action='ignore')
                        model = ARIMA(p=auto_arima.order[0], d=auto_arima.order[1], q=auto_arima.order[2])
                    except Exception as e:
                        print(f"AutoARIMA failed, reverting to defaults. Error: {e}")
                        model = ARIMA()
                else:
                    pdq_str = hyperparameters.get('arima_pdq', '')
                    try:
                        p, d, q = map(int, pdq_str.split(','))
                        model = ARIMA(p=p, d=d, q=q)
                    except:
                        model = ARIMA()
            elif model_name_lower == 'exponential smoothing':
                model = ExponentialSmoothing()
            elif model_name_lower == 'lightgbm':
                if auto_tune:
                    lags = 15 # default
                    # basic linear gridsearch
                    best_mape = float('inf')
                    best_lag = 15
                    for l in [5, 10, 15, 20]:
                        try:
                            tm = LightGBMModel(lags=l, output_chunk_length=horizon if horizon < l else min(5, l))
                            tm.fit(train, past_covariates=cov_series)
                            p = tm.predict(n=len(val), past_covariates=cov_series)
                            m = float(mape(val, p))
                            if m < best_mape:
                                best_mape = m
                                best_lag = l
                        except: continue
                    
                    model = LightGBMModel(lags=best_lag, output_chunk_length=horizon if horizon < best_lag else min(5, best_lag))
                else:
                    try:
                        lags = int(hyperparameters.get('lgbm_lags', '15'))
                    except:
                        lags = 15
                    model = LightGBMModel(lags=max(1, lags), output_chunk_length=horizon if horizon < max(1, lags) else min(5, max(1, lags)))
            elif model_name_lower == 'nbeats':
                try:
                    epochs = int(hyperparameters.get('nbeats_epochs', '10'))
                except:
                    epochs = 10
                model = NBEATSModel(
                    input_chunk_length=15, 
                    output_chunk_length=horizon if horizon < 15 else 5,
                    n_epochs=max(1, epochs), 
                    random_state=42,
                    pl_trainer_kwargs={
                        "accelerator": "cpu" # Force CPU on Mac to avoid MPS Float64/Float32 strict cast issues in Darts internals
                    }
                )
            else:
                print(f"Unknown model: {model_name}. Skipping.")
                continue

            # MLflow tracking
            mlflow.set_experiment("Time-Series-Forecasting-Dashboard")
            with mlflow.start_run(run_name=model_name):
                mlflow.log_param("model", model_name)
                mlflow.log_param("horizon", horizon)
                
                # Prepare covariate kwargs
                fit_kwargs = {}
                pred_kwargs = {}
                if cov_series is not None:
                    if getattr(model, 'supports_past_covariates', False):
                        fit_kwargs['past_covariates'] = cov_series
                        pred_kwargs['past_covariates'] = cov_series
                
                # Fit train, predict val to get metrics
                model.fit(train, **fit_kwargs)
                val_pred = model.predict(len(val), **pred_kwargs)
                
                # Calculate metrics
                try:
                    val_mape = float(mape(val, val_pred))
                    val_rmse = float(rmse(val, val_pred))
                    mlflow.log_metric("val_mape", val_mape)
                    mlflow.log_metric("val_rmse", val_rmse)
                except Exception as e:
                    print(f"Failed to calculate metrics for {model_name}: {e}")
                    val_mape = -1.0
                    val_rmse = -1.0

                metrics_data[model_name] = {
                    "mape": round(val_mape, 2) if val_mape != -1.0 else None,
                    "rmse": round(val_rmse, 2) if val_rmse != -1.0 else None
                }

                # Now refit on entire series and forecast into the future
                model.fit(series, **fit_kwargs)
                forecast = model.predict(horizon, **pred_kwargs)
                
                fcst_df = forecast.to_dataframe().reset_index()
                fcst_time = fcst_df[time_column].dt.strftime('%Y-%m-%d %H:%M:%S').tolist()
                fcst_values = [float(v) for v in fcst_df.iloc[:, 1].values]
                
                forecasts_data[model_name] = {
                    "time": fcst_time,
                    "values": fcst_values
                }

                # Optional Backtesting
                if run_backtest:
                    try:
                        # Run historical forecasts for the last 3 chunks
                        bt_horizon = min(horizon, max(1, len(series) // 10))
                        backtest = model.historical_forecasts(
                            series,
                            past_covariates=cov_series,
                            start=len(series) - (bt_horizon * 3), # test the last 3 equivalent horizons
                            forecast_horizon=bt_horizon,
                            stride=bt_horizon,
                            retrain=True,
                            verbose=False
                        )
                        
                        bt_df = backtest.to_dataframe().reset_index()
                        forecasts_data[model_name]["backtest"] = {
                            "time": bt_df[time_column].dt.strftime('%Y-%m-%d %H:%M:%S').tolist(),
                            "values": [float(v) for v in bt_df.iloc[:, 1].values]
                        }
                    except Exception as e:
                        print(f"Backtesting failed for {model_name}: {e}")

        except Exception as e:
            print(f"An error occurred during forecasting for model {model_name}: {e}")
            # Optionally log this failure to MLflow or store it in metrics_data
            metrics_data[model_name] = {
                "mape": None,
                "rmse": None,
                "error": str(e)
            }
            forecasts_data[model_name] = {
                "time": [],
                "values": []
            }

    return {
        "historical": {
            "time": hist_time,
            "values": hist_values
        },
        "forecasts": forecasts_data,
        "metrics": metrics_data
    }

def run_exploration(df, time_column, value_column):
    """
    Run exploratory data analysis on the time series dataset.
    """
    df[time_column] = pd.to_datetime(df[time_column])
    df = df.sort_values(by=time_column).reset_index(drop=True)
    
    # Calculate basic stats
    summary = {
        "min_date": df[time_column].min().strftime('%Y-%m-%d'),
        "max_date": df[time_column].max().strftime('%Y-%m-%d'),
        "total_rows": len(df),
        "mean": round(df[value_column].mean(), 2) if pd.notnull(df[value_column].mean()) else 0,
        "std": round(df[value_column].std(), 2) if pd.notnull(df[value_column].std()) else 0,
        "min": round(df[value_column].min(), 2) if pd.notnull(df[value_column].min()) else 0,
        "max": round(df[value_column].max(), 2) if pd.notnull(df[value_column].max()) else 0,
    }

    # Handle frequency for decomposition
    df_idx = df.set_index(time_column).copy()
    inferred_freq = pd.infer_freq(df_idx.index)
    if not inferred_freq:
        diffs = df_idx.index.to_series().diff().value_counts()
        if not diffs.empty:
            inferred_freq = diffs.idxmax()
            df_idx = df_idx.resample(inferred_freq).ffill()
    else:
        df_idx = df_idx.asfreq(inferred_freq).ffill()

    # Aggregations (handle deprecated 'M' resample warning by using 'ME')
    try:
        daily = df_idx.resample('D').mean().dropna()
    except:
        daily = pd.DataFrame()
        
    try:
        weekly = df_idx.resample('W').mean().dropna()
    except:
        weekly = pd.DataFrame()
        
    try:
        monthly = df_idx.resample('ME').mean().dropna()
    except:
        try:
            monthly = df_idx.resample('M').mean().dropna()
        except:
            monthly = pd.DataFrame()

    aggregations = {
        "daily": {
            "time": daily.index.strftime('%Y-%m-%d').tolist() if not daily.empty else [],
            "values": daily[value_column].round(2).tolist() if not daily.empty else []
        },
        "weekly": {
            "time": weekly.index.strftime('%Y-%m-%d').tolist() if not weekly.empty else [],
            "values": weekly[value_column].round(2).tolist() if not weekly.empty else []
        },
        "monthly": {
            "time": monthly.index.strftime('%Y-%m-%d').tolist() if not monthly.empty else [],
            "values": monthly[value_column].round(2).tolist() if not monthly.empty else []
        }
    }

    # Seasonal Decomposition
    decomposition_data = None
    try:
        # Try to infer a reasonable period
        period = 7 # default for daily
        if inferred_freq:
            freq_str = str(inferred_freq).upper()
            if 'M' in freq_str:
                period = 12
            elif 'H' in freq_str:
                period = 24
            elif 'Q' in freq_str:
                period = 4
        
        # In case we have less than 2 full cycles, fallback
        if len(df_idx) < 2 * period:
            period = max(2, len(df_idx) // 2)

        if len(df_idx) >= 2 * period and period > 1:
            decomp = seasonal_decompose(df_idx[value_column], model='additive', period=period)
            
            clean_resid = decomp.resid.dropna()
            
            try:
                nlags = min(40, len(clean_resid) // 2 - 1)
                if nlags > 0:
                    acf_vals = acf(clean_resid, nlags=nlags)
                    pacf_vals = pacf(clean_resid, nlags=nlags, method='ywm')
                else:
                    acf_vals = []
                    pacf_vals = []
            except Exception as e:
                print(f"ACF/PACF failed: {e}")
                acf_vals = []
                pacf_vals = []
                
            decomposition_data = {
                "time": df_idx.index.strftime('%Y-%m-%d %H:%M:%S').tolist(),
                "observed": decomp.observed.fillna(0).round(2).tolist(),
                "trend": decomp.trend.fillna(0).round(2).tolist(),
                "seasonal": decomp.seasonal.fillna(0).round(2).tolist(),
                "resid": decomp.resid.fillna(0).round(2).tolist(),
                "acf": acf_vals.tolist() if hasattr(acf_vals, 'tolist') else list(acf_vals),
                "pacf": pacf_vals.tolist() if hasattr(pacf_vals, 'tolist') else list(pacf_vals)
            }
    except Exception as e:
        print(f"Decomposition failed: {e}")

    return {
        "summary": summary,
        "aggregations": aggregations,
        "decomposition": decomposition_data
    }
