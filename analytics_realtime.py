"""
Real-Time Statistical Arbitrage Analytics Engine
Implements Kalman Filter, Cointegration, Z-Score for pairs trading
"""

import numpy as np
import pandas as pd
from scipy import stats
from collections import deque
from dataclasses import dataclass
from typing import Tuple, Optional
import warnings
warnings.filterwarnings('ignore')

try:
    from statsmodels.tsa.stattools import coint, adfuller
    STATSMODELS_AVAILABLE = True
except ImportError:
    STATSMODELS_AVAILABLE = False


@dataclass
class PairStats:
    """Statistics for a trading pair"""
    symbol_a: str
    symbol_b: str
    hedge_ratio: float
    spread: float
    zscore: float
    correlation: float
    cointegration_pvalue: Optional[float] = None
    is_cointegrated: bool = False
    

class KalmanFilter:
    """
    Kalman Filter for dynamic hedge ratio estimation
    Much better than static OLS for real-time trading
    """
    
    def __init__(self, delta=1e-4, initial_state=1.0, initial_variance=1.0):
        """
        Args:
            delta: Process noise (how much hedge ratio can change)
            initial_state: Starting hedge ratio estimate
            initial_variance: Initial uncertainty
        """
        self.delta = delta
        self.state = initial_state  # Hedge ratio estimate
        self.variance = initial_variance  # Uncertainty
        self.predictions = []
        
    def update(self, price_a: float, price_b: float) -> float:
        """
        Update hedge ratio with new price observation
        
        Args:
            price_a: Price of asset A
            price_b: Price of asset B
            
        Returns:
            Updated hedge ratio
        """
        # Prediction step
        pred_state = self.state
        pred_variance = self.variance + self.delta
        
        # Update step
        # Observation: price_a = hedge_ratio * price_b + error
        measurement = price_a / price_b if price_b != 0 else self.state
        innovation = measurement - pred_state
        innovation_variance = pred_variance + price_b ** 2
        
        # Kalman gain
        kalman_gain = pred_variance / innovation_variance
        
        # Update estimates
        self.state = pred_state + kalman_gain * innovation
        self.variance = (1 - kalman_gain) * pred_variance
        
        self.predictions.append(self.state)
        
        return self.state


class RealTimeAnalytics:
    """
    Real-time analytics engine for pairs trading
    Processes streaming data and calculates trading signals
    """
    
    def __init__(self, window_size=100, zscore_window=20):
        """
        Args:
            window_size: Number of data points for calculations
            zscore_window: Rolling window for Z-score calculation
        """
        self.window_size = window_size
        self.zscore_window = zscore_window
        
        # Data buffers per symbol
        self.prices = {}  # symbol -> deque of prices
        self.timestamps = {}  # symbol -> deque of timestamps
        
        # Kalman filters for each pair
        self.kalman_filters = {}  # (symbol_a, symbol_b) -> KalmanFilter
        
        # Statistics cache
        self.pair_stats = {}  # (symbol_a, symbol_b) -> PairStats
        
        # Spread history
        self.spreads = {}  # (symbol_a, symbol_b) -> deque of spreads
        self.zscores = {}  # (symbol_a, symbol_b) -> deque of z-scores
        
    def add_price(self, symbol: str, price: float, timestamp: pd.Timestamp):
        """Add a new price observation"""
        if symbol not in self.prices:
            self.prices[symbol] = deque(maxlen=self.window_size)
            self.timestamps[symbol] = deque(maxlen=self.window_size)
        
        self.prices[symbol].append(price)
        self.timestamps[symbol].append(timestamp)
    
    def get_kalman_filter(self, symbol_a: str, symbol_b: str) -> KalmanFilter:
        """Get or create Kalman filter for a pair"""
        pair = (symbol_a, symbol_b)
        if pair not in self.kalman_filters:
            # Initialize with OLS estimate if we have enough data
            if (len(self.prices.get(symbol_a, [])) >= 20 and 
                len(self.prices.get(symbol_b, [])) >= 20):
                prices_a = np.array(list(self.prices[symbol_a]))
                prices_b = np.array(list(self.prices[symbol_b]))
                
                # Ensure same length
                min_len = min(len(prices_a), len(prices_b))
                prices_a = prices_a[-min_len:]
                prices_b = prices_b[-min_len:]
                
                if min_len >= 20:
                    initial_ratio = np.polyfit(prices_b, prices_a, 1)[0]
                else:
                    initial_ratio = 1.0
            else:
                initial_ratio = 1.0
            
            self.kalman_filters[pair] = KalmanFilter(
                delta=1e-4,
                initial_state=initial_ratio,
                initial_variance=1.0
            )
        
        return self.kalman_filters[pair]
    
    def calculate_ols_hedge_ratio(self, symbol_a: str, symbol_b: str) -> float:
        """Calculate static hedge ratio using OLS regression"""
        if symbol_a not in self.prices or symbol_b not in self.prices:
            return 1.0
        
        prices_a = np.array(list(self.prices[symbol_a]))
        prices_b = np.array(list(self.prices[symbol_b]))
        
        # Ensure same length
        min_len = min(len(prices_a), len(prices_b))
        if min_len < 20:
            return 1.0
        
        # Use last N points
        n = min(min_len, 500)
        prices_a = prices_a[-n:]
        prices_b = prices_b[-n:]
        
        # Remove any zeros
        mask = (prices_a > 0) & (prices_b > 0)
        prices_a = prices_a[mask]
        prices_b = prices_b[mask]
        
        if len(prices_a) < 20:
            return 1.0
        
        # OLS: price_a = alpha + beta * price_b
        # We want beta (the hedge ratio)
        # Using numpy's polyfit: returns [slope, intercept]
        coeffs = np.polyfit(prices_b, prices_a, 1)
        beta = coeffs[0]
        
        # Hedge ratio should be positive and reasonable
        # For BTC/ETH, expect ~25-35
        if beta < 0:
            # If negative, data might be inverted - take absolute
            beta = abs(beta)
        
        # Sanity check - if unreasonable, use simple ratio
        if beta < 0.1 or beta > 1000:
            beta = float(np.mean(prices_a) / np.mean(prices_b))
        
        return float(beta)
    
    def calculate_spread(self, symbol_a: str, symbol_b: str, hedge_ratio: float) -> float:
        """Calculate spread: price_a - hedge_ratio * price_b"""
        if symbol_a not in self.prices or symbol_b not in self.prices:
            return 0.0
        
        if len(self.prices[symbol_a]) == 0 or len(self.prices[symbol_b]) == 0:
            return 0.0
        
        price_a = list(self.prices[symbol_a])[-1]
        price_b = list(self.prices[symbol_b])[-1]
        
        spread = price_a - hedge_ratio * price_b
        
        # Store spread
        pair = (symbol_a, symbol_b)
        if pair not in self.spreads:
            self.spreads[pair] = deque(maxlen=self.window_size)
        self.spreads[pair].append(spread)
        
        return spread
    
    def calculate_zscore(self, symbol_a: str, symbol_b: str) -> float:
        """Calculate Z-score of the spread"""
        pair = (symbol_a, symbol_b)
        
        if pair not in self.spreads or len(self.spreads[pair]) < self.zscore_window:
            return 0.0
        
        recent_spreads = list(self.spreads[pair])[-self.zscore_window:]
        mean_spread = np.mean(recent_spreads)
        std_spread = np.std(recent_spreads)
        
        if std_spread == 0:
            return 0.0
        
        current_spread = recent_spreads[-1]
        zscore = (current_spread - mean_spread) / std_spread
        
        # Store z-score
        if pair not in self.zscores:
            self.zscores[pair] = deque(maxlen=self.window_size)
        self.zscores[pair].append(zscore)
        
        return zscore
    
    def calculate_correlation(self, symbol_a: str, symbol_b: str) -> float:
        """Calculate rolling correlation between two assets using returns"""
        if symbol_a not in self.prices or symbol_b not in self.prices:
            return 0.0
        
        prices_a = np.array(list(self.prices[symbol_a]))
        prices_b = np.array(list(self.prices[symbol_b]))
        
        # Ensure same length
        min_len = min(len(prices_a), len(prices_b))
        if min_len < 30:
            return 0.0
        
        # Use last N points
        n = min(min_len, 200)
        prices_a = prices_a[-n:]
        prices_b = prices_b[-n:]
        
        # Remove zeros
        mask = (prices_a > 0) & (prices_b > 0)
        prices_a = prices_a[mask]
        prices_b = prices_b[mask]
        
        if len(prices_a) < 30:
            return 0.0
        
        # Calculate log returns for better statistical properties
        returns_a = np.diff(np.log(prices_a))
        returns_b = np.diff(np.log(prices_b))
        
        if len(returns_a) < 20:
            return 0.0
        
        # Calculate correlation
        correlation_matrix = np.corrcoef(returns_a, returns_b)
        correlation = correlation_matrix[0, 1]
        
        # Handle NaN
        if np.isnan(correlation):
            return 0.0
        
        return float(correlation)
    
    def test_cointegration(self, symbol_a: str, symbol_b: str) -> Tuple[bool, float]:
        """
        Test if two assets are cointegrated using Engle-Granger test
        
        Returns:
            (is_cointegrated, p_value)
        """
        if not STATSMODELS_AVAILABLE:
            return False, 1.0
        
        if symbol_a not in self.prices or symbol_b not in self.prices:
            return False, 1.0
        
        prices_a = np.array(list(self.prices[symbol_a]))
        prices_b = np.array(list(self.prices[symbol_b]))
        
        # Ensure same length
        min_len = min(len(prices_a), len(prices_b))
        if min_len < 30:
            return False, 1.0
        
        prices_a = prices_a[-min_len:]
        prices_b = prices_b[-min_len:]
        
        try:
            # Engle-Granger cointegration test
            score, pvalue, _ = coint(prices_a, prices_b)
            is_cointegrated = pvalue < 0.05  # 95% confidence
            return is_cointegrated, pvalue
        except:
            return False, 1.0
    
    def test_stationarity(self, symbol_a: str, symbol_b: str) -> Tuple[bool, float]:
        """
        Test if spread is stationary using ADF test
        
        Returns:
            (is_stationary, p_value)
        """
        if not STATSMODELS_AVAILABLE:
            return False, 1.0
        
        pair = (symbol_a, symbol_b)
        if pair not in self.spreads or len(self.spreads[pair]) < 30:
            return False, 1.0
        
        spreads = np.array(list(self.spreads[pair]))
        
        try:
            # Augmented Dickey-Fuller test
            result = adfuller(spreads, maxlag=1)
            adf_statistic, pvalue = result[0], result[1]
            is_stationary = pvalue < 0.05  # 95% confidence
            return is_stationary, pvalue
        except:
            return False, 1.0
    
    def update_pair(self, symbol_a: str, symbol_b: str, use_kalman: bool = True) -> PairStats:
        """
        Update all statistics for a trading pair
        
        Args:
            symbol_a: First asset symbol
            symbol_b: Second asset symbol
            use_kalman: Use Kalman Filter (True) or OLS (False)
            
        Returns:
            PairStats object with all statistics
        """
        # Get latest prices
        if symbol_a not in self.prices or symbol_b not in self.prices:
            return None
        
        if len(self.prices[symbol_a]) < 20 or len(self.prices[symbol_b]) < 20:
            return None
        
        price_a = list(self.prices[symbol_a])[-1]
        price_b = list(self.prices[symbol_b])[-1]
        
        # Validate prices
        if price_a <= 0 or price_b <= 0:
            return None
        
        # Calculate hedge ratio
        if use_kalman:
            kf = self.get_kalman_filter(symbol_a, symbol_b)
            # Kalman takes (x, y) where y = beta * x
            # We want: price_a = beta * price_b
            hedge_ratio = kf.update(price_b, price_a)
        else:
            hedge_ratio = self.calculate_ols_hedge_ratio(symbol_a, symbol_b)
        
        # Calculate spread
        spread = self.calculate_spread(symbol_a, symbol_b, hedge_ratio)
        
        # Calculate Z-score
        zscore = self.calculate_zscore(symbol_a, symbol_b)
        
        # Calculate correlation
        correlation = self.calculate_correlation(symbol_a, symbol_b)
        
        # Test cointegration (expensive, do periodically)
        pair = (symbol_a, symbol_b)
        if pair not in self.pair_stats or len(self.spreads.get(pair, [])) % 50 == 0:
            is_cointegrated, pvalue = self.test_cointegration(symbol_a, symbol_b)
        else:
            stats = self.pair_stats.get(pair)
            is_cointegrated = stats.is_cointegrated if stats else False
            pvalue = stats.cointegration_pvalue if stats else None
        
        # Create stats object
        stats = PairStats(
            symbol_a=symbol_a,
            symbol_b=symbol_b,
            hedge_ratio=float(hedge_ratio),
            spread=float(spread),
            zscore=float(zscore),
            correlation=float(correlation),
            cointegration_pvalue=float(pvalue) if pvalue else None,
            is_cointegrated=is_cointegrated
        )
        
        self.pair_stats[pair] = stats
        return stats
    
    def get_trading_signal(self, symbol_a: str, symbol_b: str, 
                          entry_threshold: float = 2.0,
                          exit_threshold: float = 0.5) -> str:
        """
        Generate trading signal based on Z-score
        
        Args:
            symbol_a: First asset
            symbol_b: Second asset
            entry_threshold: Z-score threshold to enter trade
            exit_threshold: Z-score threshold to exit trade
            
        Returns:
            Signal: 'LONG_A_SHORT_B', 'SHORT_A_LONG_B', 'EXIT', or 'HOLD'
        """
        pair = (symbol_a, symbol_b)
        stats = self.pair_stats.get(pair)
        
        if not stats:
            return 'HOLD'
        
        zscore = stats.zscore
        
        # Entry signals
        if zscore > entry_threshold:
            return 'SHORT_A_LONG_B'  # Spread too high, bet on mean reversion
        elif zscore < -entry_threshold:
            return 'LONG_A_SHORT_B'  # Spread too low, bet on mean reversion
        
        # Exit signals
        if abs(zscore) < exit_threshold:
            return 'EXIT'
        
        return 'HOLD'
    
    def get_spread_history(self, symbol_a: str, symbol_b: str, n: int = None) -> pd.DataFrame:
        """Get spread history as DataFrame"""
        pair = (symbol_a, symbol_b)
        
        if pair not in self.spreads:
            return pd.DataFrame()
        
        spreads = list(self.spreads[pair])
        zscores = list(self.zscores.get(pair, []))
        
        if n:
            spreads = spreads[-n:]
        
        # Get timestamps from symbol_a (match the length of spreads)
        timestamps = list(self.timestamps.get(symbol_a, []))[-len(spreads):]
        
        # Ensure zscores match length (pad with zeros if needed)
        if len(zscores) < len(spreads):
            zscores = [0] * (len(spreads) - len(zscores)) + zscores
        elif len(zscores) > len(spreads):
            zscores = zscores[-len(spreads):]
        
        # Ensure timestamps match length
        if len(timestamps) < len(spreads):
            # If not enough timestamps, use indices
            timestamps = list(range(len(spreads)))
        elif len(timestamps) > len(spreads):
            timestamps = timestamps[-len(spreads):]
        
        df = pd.DataFrame({
            'timestamp': timestamps,
            'spread': spreads,
            'zscore': zscores
        })
        
        return df
    
    def get_summary(self) -> dict:
        """Get summary of all tracked pairs"""
        summary = {
            'symbols': list(self.prices.keys()),
            'pairs': [],
            'data_points': {symbol: len(prices) for symbol, prices in self.prices.items()}
        }
        
        for pair, stats in self.pair_stats.items():
            summary['pairs'].append({
                'pair': f"{stats.symbol_a}/{stats.symbol_b}",
                'hedge_ratio': stats.hedge_ratio,
                'zscore': stats.zscore,
                'correlation': stats.correlation,
                'is_cointegrated': stats.is_cointegrated,
                'signal': self.get_trading_signal(stats.symbol_a, stats.symbol_b)
            })
        
        return summary
