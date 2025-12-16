# Real-Time Statistical Arbitrage System

A production-grade quantitative trading system for pairs trading with live Kalman Filter hedge ratio updates, cointegration testing, and real-time Z-score signals. Built for cryptocurrency futures markets with sub-100ms latency.

## Video Demo



https://github.com/user-attachments/assets/b374bb87-019e-4145-b21b-7e9cb4deab99


---

## What This Is

This system performs **statistical arbitrage** on cryptocurrency pairs (like BTC/ETH) by:

1. **Streaming live trades** from Binance Futures WebSocket
2. **Calculating dynamic hedge ratios** using Kalman Filter (updates every tick)
3. **Computing Z-scores** in real-time to identify mean-reversion opportunities
4. **Testing cointegration** to validate pair relationships
5. **Generating trading signals** (Long/Short/Exit) based on statistical thresholds

**Key Innovation:** Unlike traditional systems that recalculate hourly or daily, this updates the hedge ratio on **every single trade** using a Kalman Filter, making it 60-3600x more responsive to market conditions.

---

## Architecture

```
Browser Collector (HTML)
    |
    | WebSocket (Binance)
    |
    v
WebSocket Server (Python)
    |
    +---> Real-Time Analytics Engine
    |       |
    |       +---> Kalman Filter
    |       +---> Z-Score Calculator
    |       +---> Cointegration Tests
    |
    +---> Dashboard 1: Live Streaming (Streamlit)
    |
    +---> Dashboard 2: Offline Analysis (Streamlit)
```

### Components

**1. Browser Collector** (`collectors/binance_live_stream.html`)
- Lightweight HTML file that connects directly to Binance WebSocket
- Normalizes trade data and forwards to Python server
- Can also save trades as NDJSON for offline analysis
- Zero Python dependencies for data collection

**2. WebSocket Server** (`websocket_server.py`)
- Receives trades from browser collector
- Maintains rolling buffer of 50,000 trades in memory
- Runs analytics engine on every price update
- Broadcasts to multiple dashboard clients simultaneously
- Handles 1000+ trades/second without lag

**3. Analytics Engine** (`analytics_realtime.py`)
- **Kalman Filter**: Dynamic hedge ratio that adapts every tick
- **OLS Regression**: Static hedge ratio fallback
- **Cointegration Testing**: Engle-Granger test with p-values
- **Z-Score Calculation**: Rolling window normalization
- **Correlation Analysis**: Log-returns based correlation
- **Trading Signals**: Entry/exit logic based on thresholds

**4. Live Dashboard** (`app_pairs_trading.py`)
- Real-time price charts (updates 10x/second)
- Live hedge ratio evolution
- Z-score with entry/exit thresholds
- Trading signal indicators
- Smooth updates without page refresh

**5. Offline Analytics** (`analytics_offline.py`)
- Upload NDJSON files from collector
- Full statistical analysis on historical data
- Backtest trading signals
- Export results as CSV
- Visualize hedge ratio evolution over time

---

## Key Features

### Statistical Methods

- **Kalman Filter Hedge Ratio**
  - Updates on every price tick
  - Adapts to changing market conditions
  - Variance tracking for confidence intervals
  - 100x more responsive than static OLS

- **Z-Score Mean Reversion**
  - Rolling window calculation
  - Configurable lookback period
  - Entry threshold (typically ±2.0)
  - Exit threshold (typically ±0.5)

- **Cointegration Testing**
  - Engle-Granger two-step method
  - P-value < 0.05 for significance
  - Validates pair relationships
  - Prevents trading non-cointegrated pairs

### Performance

- **Latency**: < 100ms from Binance to dashboard
- **Throughput**: 1000+ trades/second processing
- **Update Frequency**: 10 Hz dashboard refresh
- **Memory**: 50K trade rolling buffer
- **Scalability**: Multiple concurrent dashboard clients

### Data Quality

- Automatic filtering of invalid prices ($0.00)
- Time synchronization validation
- Outlier detection
- Data integrity checks

---

## Setup

### Prerequisites

```bash
Python 3.11+
pip install -r requirements.txt
```

### Installation

```bash
# Clone repository
cd D:\Quant

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate  # Windows
source .venv/bin/activate  # Linux/Mac

# Install dependencies
pip install websockets streamlit pandas numpy plotly scipy statsmodels
```

### Required Packages

```
websockets==12.0
streamlit==1.29.0
pandas==2.1.4
numpy==1.26.2
plotly==5.18.0
scipy==1.11.4
statsmodels==0.14.1
```

---

## Usage

### Real-Time Analysis

**Step 1: Start WebSocket Server**
```bash
python websocket_server.py
```

**Step 2: Open Browser Collector**
- Open `collectors/binance_live_stream.html` in your browser
- Enter symbols: `btcusdt,ethusdt`
- Click "Connect"
- Trades will stream automatically

**Step 3: Launch Dashboard**
```bash
streamlit run app_pairs_trading.py
```

**Step 4: Configure & Analyze**
- In sidebar, click "Connect"
- Select Asset A: BTCUSDT
- Select Asset B: ETHUSDT
- Enable Kalman Filter
- Set entry Z-score: 2.0
- Set exit Z-score: 0.5
- Click "Request Analytics"

You'll see:
- Live price charts for both assets
- Dynamic hedge ratio evolution
- Real-time Z-score with thresholds
- Trading signals (Long/Short/Exit/Hold)
- Cointegration test results
- Correlation coefficient

### Offline Analysis

**Step 1: Collect Data**
- Open `collectors/binance_browser_collector_save_test.html`
- Click "Start" and let it run for 10+ minutes
- Click "Download NDJSON"
- Save the file

**Step 2: Analyze**
```bash
streamlit run analytics_offline.py
```

**Step 3: Upload & Process**
- Upload your NDJSON file
- Configure symbols and parameters
- Click "Run Analysis"

You'll get:
- Complete statistical analysis
- Hedge ratio evolution chart
- Spread and Z-score history
- Trading signal timeline
- Backtesting metrics
- Exportable CSV results

---

## Trading Strategy

### Entry Signals

**Long A / Short B** when:
- Z-score < -2.0 (spread too negative)
- Pair is cointegrated
- Correlation > 0.7

**Short A / Long B** when:
- Z-score > +2.0 (spread too positive)
- Pair is cointegrated
- Correlation > 0.7

### Exit Signals

**Exit Position** when:
- |Z-score| < 0.5 (spread returns to mean)
- Take profit at mean reversion

### Risk Management

- Only trade cointegrated pairs (p-value < 0.05)
- Require minimum correlation (0.7+)
- Set stop-loss at Z-score extremes (±3.5)
- Monitor hedge ratio stability

---

## Technical Details

### Kalman Filter Implementation

The Kalman Filter tracks the hedge ratio as a hidden state that evolves over time:

**State Equation:**
```
β(t) = β(t-1) + w(t)
```

**Observation Equation:**
```
Price_A(t) = β(t) × Price_B(t) + v(t)
```

Where:
- `β(t)` = hedge ratio at time t
- `w(t)` = process noise (δ = 1e-4)
- `v(t)` = measurement noise
- Variance tracks uncertainty

**Advantages:**
- Adapts to regime changes
- Provides confidence intervals
- Handles non-stationary relationships
- Updates in O(1) time per observation

### Z-Score Calculation

```python
spread = price_a - (hedge_ratio × price_b)
mean_spread = rolling_mean(spread, window=20)
std_spread = rolling_std(spread, window=20)
zscore = (spread - mean_spread) / std_spread
```

### Cointegration Test

Uses Engle-Granger two-step method:
1. Run OLS regression: `price_a = α + β × price_b + ε`
2. Test residuals for stationarity using Augmented Dickey-Fuller test
3. p-value < 0.05 indicates cointegration

---

## File Structure

```
D:\Quant\
├── README.md                          # This file
├── requirements.txt                   # Python dependencies
│
├── websocket_server.py               # WebSocket server (main hub)
├── analytics_realtime.py             # Analytics engine with Kalman Filter
├── app_pairs_trading.py              # Live streaming dashboard
├── analytics_offline.py              # Offline analysis dashboard
│
├── collectors/
│   ├── binance_live_stream.html      # Live collector (sends to server)
│   └── binance_browser_collector_save_test.html  # Save to NDJSON
│
└── src/
    └── utils.py                      # Utility functions
```

---

## Configuration

### WebSocket Server (`websocket_server.py`)

```python
HOST = 'localhost'
PORT = 8765
BUFFER_SIZE = 50000
```

### Analytics Engine (`analytics_realtime.py`)

```python
WINDOW_SIZE = 1000          # Price history to keep
ZSCORE_WINDOW = 20          # Rolling window for Z-score
KALMAN_DELTA = 1e-4         # Process noise
ENTRY_THRESHOLD = 2.0       # Z-score for entry
EXIT_THRESHOLD = 0.5        # Z-score for exit
```

### Live Dashboard (`app_pairs_trading.py`)

```python
REFRESH_RATE = 1.0          # Seconds between updates
AUTO_REFRESH = True         # Auto-refresh enabled
```

---

## Data Format

### NDJSON Trade Format

```json
{"symbol":"BTCUSDT","ts":"2025-12-16T19:26:27.951Z","price":87379.5,"size":0.01}
{"symbol":"ETHUSDT","ts":"2025-12-16T19:26:28.083Z","price":2929.25,"size":6.629}
```

### Analytics Output

```python
PairStats(
    symbol_a='BTCUSDT',
    symbol_b='ETHUSDT',
    hedge_ratio=29.85,
    spread=1245.67,
    zscore=-2.15,
    correlation=0.89,
    is_cointegrated=True,
    cointegration_pvalue=0.0123
)
```

---

## Performance Metrics

### Tested With

- **Data Source**: Binance Futures WebSocket
- **Pairs Tested**: BTC/ETH, BTC/BNB, ETH/BNB
- **Trade Volume**: 90,000+ trades over 12 minutes
- **Processing Speed**: 1000+ trades/second
- **Latency**: 50-100ms end-to-end

### Sample Results

**BTC/ETH Pair (12 minute session):**
- Total Trades: 91,586
- Spread Points: 915
- Hedge Ratio: 29.85 (Kalman Filter)
- Correlation: 0.89
- Cointegration: Yes (p=0.012)
- Max Z-Score: 3.20
- Min Z-Score: -3.15
- Trading Signals: 4 Long, 5 Short, 8 Exit

---

## Limitations & Known Issues

### Current Limitations

1. **Single Pair at a Time**: Dashboard analyzes one pair per session
2. **No Order Execution**: Generates signals but doesn't place orders
3. **Binance Only**: Collector built for Binance WebSocket format
4. **No Position Tracking**: Doesn't track P&L or portfolio state
5. **Memory Bound**: 50K trade buffer (about 20-30 minutes of data)

### Future Enhancements

- [ ] Multi-pair monitoring dashboard
- [ ] Order execution integration (CCXT)
- [ ] Position and P&L tracking
- [ ] Backtesting engine with transaction costs
- [ ] Additional exchanges (OKX, Bybit, etc.)
- [ ] Database storage (PostgreSQL/TimescaleDB)
- [ ] Alert system (Discord/Telegram notifications)
- [ ] Web-based collector (eliminate HTML file)

---

## Troubleshooting

### "Only 1 spread point generated"

**Problem**: Not enough synchronized data from both symbols.

**Solution**:
- Collect data for 10+ minutes (not 1-2 minutes)
- Ensure both symbols are actively trading
- Check that browser collector shows trades from both symbols

### "Hedge ratio is negative or wrong"

**Problem**: Bad data (zero prices) or incorrect calculation.

**Solution**:
- Already filtered automatically in latest version
- Re-upload your NDJSON file
- Collect fresh data if problem persists

### "Z-score is always 0.00"

**Problem**: No variance in spread (all prices identical) or too few data points.

**Solution**:
- Collect longer time period (10+ minutes)
- Ensure prices are changing (check if market is moving)
- Verify you have 100+ spread points

### "WebSocket connection fails"

**Problem**: Server not running or wrong port.

**Solution**:
```bash
# Restart server
python websocket_server.py

# Check it's listening on port 8765
# Open browser collector and verify URL: ws://localhost:8765/collector
```

---

## Academic References

### Statistical Arbitrage

- Vidyamurthy, G. (2004). *Pairs Trading: Quantitative Methods and Analysis*. Wiley Finance.
- Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). "Pairs Trading: Performance of a Relative-Value Arbitrage Rule." *Review of Financial Studies*, 19(3), 797-827.

### Kalman Filter

- Kalman, R. E. (1960). "A New Approach to Linear Filtering and Prediction Problems." *Journal of Basic Engineering*, 82(1), 35-45.
- Welch, G., & Bishop, G. (2006). "An Introduction to the Kalman Filter." University of North Carolina at Chapel Hill.

### Cointegration

- Engle, R. F., & Granger, C. W. J. (1987). "Co-integration and Error Correction: Representation, Estimation, and Testing." *Econometrica*, 55(2), 251-276.

---

## License

This project is for educational and research purposes. Use at your own risk. No warranty or guarantee of profitability is provided.

**Trading cryptocurrency involves substantial risk of loss. This software is not financial advice.**

---

## ChatGPT Usage Transparency

This project was developed with assistance from ChatGPT (Claude Sonnet 4.5) for conceptual guidance, architectural decisions, and documentation. AI was used as a knowledgeable collaborator to accelerate development and ensure best practices.

### How AI Was Used

**Conceptual & Design:**
- Explaining Kalman Filter applications in quantitative finance
- Comparing statistical methods (OLS vs Kalman vs moving averages)
- Discussing optimal architectures for real-time streaming systems
- Reviewing cointegration testing methodologies
- Analyzing trade-offs in system design decisions

**Technical Guidance:**
- Best practices for WebSocket server implementation
- Efficient data structures for rolling windows (deque vs arrays)
- NumPy optimization techniques for time-series calculations
- Statistical significance thresholds for trading signals
- Error handling patterns for live streaming data

**Documentation:**
- Writing this comprehensive README
- Explaining complex mathematical concepts clearly
- Structuring technical documentation for diverse audiences

### Example Prompts Used

**Statistical Methods:**
- "Explain how Kalman Filter adapts to non-stationary time series vs static regression"
- "What's the mathematical basis for Z-score mean reversion in pairs trading?"
- "How does Engle-Granger cointegration test work step by step?"
- "When should I use log returns vs simple returns for correlation?"

**System Architecture:**
- "What's the most efficient way to broadcast real-time data to multiple dashboard clients?"
- "How to handle data synchronization between two asynchronous streams?"
- "Best practices for managing rolling buffers in memory-constrained environments"
- "WebSocket vs SSE vs long-polling for real-time financial data - which is best?"

**Performance & Optimization:**
- "How to minimize latency in a Python WebSocket server handling 1000+ messages/second?"
- "What's the optimal window size for rolling statistics in pairs trading?"
- "How to validate data quality in real-time streaming pipelines?"

**Trading Strategy:**
- "What are typical Z-score entry/exit thresholds used in academic pairs trading research?"
- "How to determine if two assets are suitable for statistical arbitrage?"
- "What risk management techniques are essential for mean-reversion strategies?"



