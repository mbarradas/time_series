import pandas as pd
import numpy as np

def generate_sample_data(n_points=365):
    dates = pd.date_range(start='2020-01-01', periods=n_points, freq='D')
    
    t = np.arange(n_points)
    trend = t * 0.05
    seasonality = 10 * np.sin(2 * np.pi * t / 30)  # Monthly seasonality
    noise = np.random.normal(0, 2, n_points)
    
    value = 50 + trend + seasonality + noise
    
    df = pd.DataFrame({
        'date': dates,
        'value': value
    })
    
    df.to_csv('sample_data.csv', index=False)
    print(f"Saved {n_points} rows to sample_data.csv")
    
    df.to_excel('sample_data.xlsx', index=False)
    print(f"Saved {n_points} rows to sample_data.xlsx")
    
    df.to_json('sample_data.json', orient='records')
    print(f"Saved {n_points} rows to sample_data.json")

if __name__ == "__main__":
    generate_sample_data()
