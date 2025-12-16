"""
Utility functions for data normalization and handling
"""

import pandas as pd
from typing import Dict, List
from datetime import datetime


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize different data formats to a standard schema
    
    Handles:
    - ts (ISO string) -> timestamp (unix ms)
    - size -> quantity
    - Different timestamp formats
    """
    df = df.copy()
    
    # Map 'ts' to 'timestamp' and convert to unix milliseconds
    if 'ts' in df.columns and 'timestamp' not in df.columns:
        # Parse ISO timestamp string to unix milliseconds
        df['timestamp'] = pd.to_datetime(df['ts']).astype('int64') // 10**6
        # Keep ts as datetime for display
        df['datetime'] = pd.to_datetime(df['ts'])
    
    # If timestamp exists but is not numeric, try to convert
    elif 'timestamp' in df.columns:
        if df['timestamp'].dtype == 'object':
            # Try parsing as ISO string
            df['timestamp'] = pd.to_datetime(df['timestamp']).astype('int64') // 10**6
        
        # Create datetime column if it doesn't exist
        if 'datetime' not in df.columns:
            df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
    
    # Map 'size' to 'quantity'
    if 'size' in df.columns and 'quantity' not in df.columns:
        df['quantity'] = df['size']
    
    # Ensure required columns exist
    required = ['symbol', 'price']
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing required column: {col}")
    
    return df


def detect_data_format(sample_dict: Dict) -> Dict[str, str]:
    """
    Detect the format of incoming data and return a mapping
    """
    mapping = {}
    
    # Timestamp detection
    if 'ts' in sample_dict:
        mapping['timestamp_col'] = 'ts'
        mapping['timestamp_type'] = 'iso_string'
    elif 'timestamp' in sample_dict:
        mapping['timestamp_col'] = 'timestamp'
        # Check if it's a number or string
        ts_val = sample_dict['timestamp']
        if isinstance(ts_val, (int, float)):
            mapping['timestamp_type'] = 'unix_ms'
        else:
            mapping['timestamp_type'] = 'iso_string'
    
    # Quantity detection
    if 'size' in sample_dict:
        mapping['quantity_col'] = 'size'
    elif 'quantity' in sample_dict:
        mapping['quantity_col'] = 'quantity'
    
    return mapping


def get_column_names(df: pd.DataFrame) -> Dict[str, str]:
    """
    Return a dictionary of standardized -> actual column names
    """
    cols = {}
    
    # Timestamp
    if 'timestamp' in df.columns:
        cols['timestamp'] = 'timestamp'
    elif 'ts' in df.columns:
        cols['timestamp'] = 'ts'
    
    # Datetime
    if 'datetime' in df.columns:
        cols['datetime'] = 'datetime'
    
    # Quantity
    if 'quantity' in df.columns:
        cols['quantity'] = 'quantity'
    elif 'size' in df.columns:
        cols['quantity'] = 'size'
    
    # Standard columns
    for col in ['symbol', 'price', 'side', 'trade_id']:
        if col in df.columns:
            cols[col] = col
    
    return cols


def format_price(price: float) -> str:
    """Format price with appropriate precision"""
    if price >= 1000:
        return f"${price:,.2f}"
    elif price >= 1:
        return f"${price:.4f}"
    else:
        return f"${price:.8f}"


def calculate_vwap(df: pd.DataFrame, price_col: str = 'price', qty_col: str = 'quantity') -> float:
    """Calculate Volume Weighted Average Price"""
    if qty_col not in df.columns:
        return df[price_col].mean()
    
    total_value = (df[price_col] * df[qty_col]).sum()
    total_volume = df[qty_col].sum()
    
    return total_value / total_volume if total_volume > 0 else 0
