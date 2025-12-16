"""
Offline Statistical Arbitrage Analytics
Processes NDJSON trade files and generates complete analysis
Run: streamlit run analytics_offline.py
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
from pathlib import Path
import sys

# Add src and parent to path
sys.path.append(str(Path(__file__).parent))
from analytics_realtime import RealTimeAnalytics

# Page config
st.set_page_config(
    page_title="📊 Offline Pairs Analytics",
    page_icon="📊",
    layout="wide"
)

# CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: 900;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .signal-box {
        padding: 1rem;
        border-radius: 10px;
        font-weight: 600;
        text-align: center;
        margin: 0.5rem 0;
    }
    .signal-long { background: linear-gradient(135deg, #10b981 0%, #059669 100%); color: white; }
    .signal-short { background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%); color: white; }
    .signal-exit { background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%); color: white; }
    .signal-hold { background: linear-gradient(135deg, #6b7280 0%, #4b5563 100%); color: white; }
</style>
""", unsafe_allow_html=True)


def load_ndjson(file_path: str) -> pd.DataFrame:
    """Load NDJSON file into DataFrame"""
    trades = []
    with open(file_path, 'r') as f:
        for line in f:
            if line.strip():
                trades.append(json.loads(line))
    
    df = pd.DataFrame(trades)
    df['ts'] = pd.to_datetime(df['ts'])
    df['symbol'] = df['symbol'].str.upper()
    df = df.sort_values('ts').reset_index(drop=True)
    
    # Filter out bad prices (zeros and negatives)
    original_len = len(df)
    df = df[df['price'] > 0]
    df = df[df['size'] > 0]
    removed = original_len - len(df)
    
    if removed > 0:
        st.warning(f"Removed {removed:,} bad trades (price=$0 or size=0)")
    
    return df


def process_analytics(df: pd.DataFrame, symbol_a: str, symbol_b: str, use_kalman: bool = True):
    """Process analytics for a pair"""
    # Calculate appropriate window sizes based on data
    symbol_a_count = len(df[df['symbol'] == symbol_a])
    symbol_b_count = len(df[df['symbol'] == symbol_b])
    min_trades = min(symbol_a_count, symbol_b_count)
    
    # Adaptive window sizing
    window_size = min(min_trades, 5000)  # Larger window
    zscore_window = min(100, max(20, min_trades // 50))  # Better z-score window
    
    st.info(f"Data: {symbol_a}={symbol_a_count:,}, {symbol_b}={symbol_b_count:,} | Window={window_size}, Z-Window={zscore_window}")
    
    analytics = RealTimeAnalytics(window_size=window_size, zscore_window=zscore_window)
    
    # Feed all data and calculate spread at EVERY trade
    st.write(f"Processing {len(df):,} trades...")
    progress_bar = st.progress(0)
    
    for i, (_, trade) in enumerate(df.iterrows()):
        analytics.add_price(trade['symbol'], trade['price'], trade['ts'])
        
        # Calculate spread whenever we have enough data from both
        if (symbol_a in analytics.prices and symbol_b in analytics.prices and
            len(analytics.prices[symbol_a]) >= 20 and len(analytics.prices[symbol_b]) >= 20):
            
            # Update statistics every 100 trades to build spread history
            if i % 100 == 0:
                analytics.update_pair(symbol_a, symbol_b, use_kalman)
        
        # Update progress
        if i % 1000 == 0:
            progress_bar.progress(min(i / len(df), 1.0))
    
    progress_bar.progress(1.0)
    
    # Final update
    stats = analytics.update_pair(symbol_a, symbol_b, use_kalman)
    spread_history = analytics.get_spread_history(symbol_a, symbol_b)
    
    # Debug output
    st.success(f"Generated {len(spread_history)} spread points")
    if len(spread_history) > 0:
        st.info(f"Spread range: {spread_history['spread'].min():.2f} to {spread_history['spread'].max():.2f}")
        st.info(f"Z-score range: {spread_history['zscore'].min():.2f} to {spread_history['zscore'].max():.2f}")
    
    return stats, spread_history, analytics


def create_price_chart(df: pd.DataFrame, symbol_a: str, symbol_b: str):
    """Create price comparison chart"""
    fig = make_subplots(
        rows=2, cols=1,
        row_heights=[0.7, 0.3],
        subplot_titles=(f'{symbol_a} vs {symbol_b} Prices', 'Volume'),
        vertical_spacing=0.08
    )
    
    # Prices
    for symbol, color in [(symbol_a, '#10b981'), (symbol_b, '#3b82f6')]:
        symbol_data = df[df['symbol'] == symbol]
        fig.add_trace(
            go.Scatter(
                x=symbol_data['ts'],
                y=symbol_data['price'],
                mode='lines',
                name=symbol,
                line=dict(color=color, width=2)
            ),
            row=1, col=1
        )
    
    # Volume
    for symbol, color in [(symbol_a, '#10b981'), (symbol_b, '#3b82f6')]:
        symbol_data = df[df['symbol'] == symbol]
        fig.add_trace(
            go.Bar(
                x=symbol_data['ts'],
                y=symbol_data['size'],
                name=f'{symbol} Volume',
                marker=dict(color=color, opacity=0.3)
            ),
            row=2, col=1
        )
    
    fig.update_layout(
        template='plotly_dark',
        height=600,
        showlegend=True,
        hovermode='x unified'
    )
    
    return fig


def create_spread_zscore_chart(spread_history: pd.DataFrame, pair_name: str):
    """Create spread and Z-score charts"""
    fig = make_subplots(
        rows=2, cols=1,
        row_heights=[0.5, 0.5],
        subplot_titles=(f'{pair_name} Spread', 'Z-Score'),
        vertical_spacing=0.08
    )
    
    # Spread
    fig.add_trace(
        go.Scatter(
            x=spread_history.index,
            y=spread_history['spread'],
            mode='lines',
            name='Spread',
            line=dict(color='#10b981', width=2),
            fill='tozeroy'
        ),
        row=1, col=1
    )
    
    mean_spread = spread_history['spread'].mean()
    fig.add_hline(y=mean_spread, line_dash="dash", line_color="#6b7280", row=1, col=1)
    
    # Z-Score
    if 'zscore' in spread_history.columns:
        fig.add_trace(
            go.Scatter(
                x=spread_history.index,
                y=spread_history['zscore'],
                mode='lines',
                name='Z-Score',
                line=dict(color='#3b82f6', width=2)
            ),
            row=2, col=1
        )
        
        # Thresholds
        fig.add_hline(y=2.0, line_dash="dash", line_color="#ef4444", row=2, col=1)
        fig.add_hline(y=-2.0, line_dash="dash", line_color="#10b981", row=2, col=1)
        fig.add_hline(y=0, line_dash="dot", line_color="#6b7280", row=2, col=1)
    
    fig.update_layout(
        template='plotly_dark',
        height=500,
        showlegend=False
    )
    
    return fig


def create_hedge_ratio_chart(analytics: RealTimeAnalytics, symbol_a: str, symbol_b: str):
    """Create hedge ratio evolution chart (Kalman Filter)"""
    pair = (symbol_a, symbol_b)
    if pair not in analytics.kalman_filters:
        return None
    
    kf = analytics.kalman_filters[pair]
    hedge_ratios = kf.predictions
    
    if not hedge_ratios:
        return None
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        y=hedge_ratios,
        mode='lines',
        name='Hedge Ratio (Kalman Filter)',
        line=dict(color='#f59e0b', width=2)
    ))
    
    fig.update_layout(
        title='Hedge Ratio Evolution (Kalman Filter)',
        xaxis_title='Trade Number',
        yaxis_title='Hedge Ratio',
        template='plotly_dark',
        height=300
    )
    
    return fig


def generate_trading_signals(spread_history: pd.DataFrame, entry_threshold: float, exit_threshold: float):
    """Generate trading signals based on Z-score"""
    signals = []
    position = 'NONE'
    
    for idx, row in spread_history.iterrows():
        zscore = row['zscore']
        signal = 'HOLD'
        
        if position == 'NONE':
            if zscore > entry_threshold:
                signal = 'SHORT_A_LONG_B'
                position = 'SHORT_A'
            elif zscore < -entry_threshold:
                signal = 'LONG_A_SHORT_B'
                position = 'LONG_A'
        
        elif position in ['LONG_A', 'SHORT_A']:
            if abs(zscore) < exit_threshold:
                signal = 'EXIT'
                position = 'NONE'
        
        signals.append({
            'index': idx,
            'zscore': zscore,
            'signal': signal,
            'position': position
        })
    
    return pd.DataFrame(signals)


def main():
    st.markdown('<div class="main-header">📊 Offline Statistical Arbitrage Analytics</div>', unsafe_allow_html=True)
    st.markdown("**Upload your NDJSON trade file and get complete pairs trading analysis**")
    
    # Sidebar
    with st.sidebar:
        st.header("⚙️ Configuration")
        
        uploaded_file = st.file_uploader("Upload NDJSON File", type=['ndjson', 'json', 'txt'])
        
        st.divider()
        
        symbol_a = st.text_input("Asset A", value="BTCUSDT").upper()
        symbol_b = st.text_input("Asset B", value="ETHUSDT").upper()
        
        st.divider()
        
        use_kalman = st.checkbox("Use Kalman Filter", value=True)
        entry_threshold = st.slider("Entry Z-Score", 1.0, 3.0, 2.0, 0.1)
        exit_threshold = st.slider("Exit Z-Score", 0.0, 1.0, 0.5, 0.1)
        
        st.divider()
        
        analyze_button = st.button("🚀 Run Analysis", use_container_width=True, type="primary")
    
    # Main area
    if not uploaded_file:
        st.info("👈 Upload your NDJSON trade file in the sidebar to begin")
        
        st.markdown("""
        ### 📋 How to Use
        
        1. **Collect Data**: Use the browser collector to save trades
        2. **Upload**: Upload the `.ndjson` file here
        3. **Configure**: Set your pair and parameters in sidebar
        4. **Analyze**: Click "🚀 Run Analysis"
        
        ### 📊 What You'll Get
        
        - ⚡ Kalman Filter dynamic hedge ratio
        - 📈 Spread and Z-Score charts
        - 🎯 Cointegration test results
        - 💹 Trading signals (Long/Short/Exit)
        - 📉 Hedge ratio evolution
        - 📊 Backtesting statistics
        """)
        
        return
    
    if analyze_button:
        with st.spinner("Processing trades..."):
            try:
                # Save uploaded file temporarily
                temp_path = Path("temp_trades.ndjson")
                with open(temp_path, 'wb') as f:
                    f.write(uploaded_file.getvalue())
                
                # Load data
                df = load_ndjson(temp_path)
                temp_path.unlink()  # Clean up
                
                st.success(f"✅ Loaded {len(df):,} trades")
                
                # Check symbols exist
                available_symbols = df['symbol'].unique()
                if symbol_a not in available_symbols or symbol_b not in available_symbols:
                    st.error(f"❌ Symbols not found. Available: {', '.join(available_symbols)}")
                    return
                
                # Show data distribution
                st.subheader("📊 Data Overview")
                col1, col2, col3 = st.columns(3)
                
                symbol_a_trades = df[df['symbol'] == symbol_a]
                symbol_b_trades = df[df['symbol'] == symbol_b]
                
                with col1:
                    st.metric(f"{symbol_a} Trades", f"{len(symbol_a_trades):,}")
                    st.metric(f"{symbol_a} Price Range", f"${symbol_a_trades['price'].min():.2f} - ${symbol_a_trades['price'].max():.2f}")
                
                with col2:
                    st.metric(f"{symbol_b} Trades", f"{len(symbol_b_trades):,}")
                    st.metric(f"{symbol_b} Price Range", f"${symbol_b_trades['price'].min():.2f} - ${symbol_b_trades['price'].max():.2f}")
                
                with col3:
                    time_span = (df['ts'].max() - df['ts'].min()).total_seconds() / 60
                    st.metric("Time Span", f"{time_span:.1f} min")
                    st.metric("Total Trades", f"{len(df):,}")
                
                # Show trade distribution over time
                st.subheader("⏱️ Trade Timing Analysis")
                
                # Check if trades overlap
                a_times = symbol_a_trades['ts']
                b_times = symbol_b_trades['ts']
                
                time_overlap = False
                if len(a_times) > 0 and len(b_times) > 0:
                    # Check if time ranges overlap
                    a_start, a_end = a_times.min(), a_times.max()
                    b_start, b_end = b_times.min(), b_times.max()
                    time_overlap = not (a_end < b_start or b_end < a_start)
                
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric(f"{symbol_a} First Trade", a_times.min().strftime('%H:%M:%S'))
                    st.metric(f"{symbol_a} Last Trade", a_times.max().strftime('%H:%M:%S'))
                with col2:
                    st.metric(f"{symbol_b} First Trade", b_times.min().strftime('%H:%M:%S'))
                    st.metric(f"{symbol_b} Last Trade", b_times.max().strftime('%H:%M:%S'))
                with col3:
                    if time_overlap:
                        st.success("✅ Time periods OVERLAP - Good!")
                    else:
                        st.error("❌ No time overlap - this won't work!")
                    
                    # Calculate trades per minute
                    trades_per_min_a = len(symbol_a_trades) / max(time_span, 1)
                    trades_per_min_b = len(symbol_b_trades) / max(time_span, 1)
                    st.metric("Trades/min", f"{symbol_a}: {trades_per_min_a:.1f}, {symbol_b}: {trades_per_min_b:.1f}")
                
                st.divider()
                
                # Process analytics
                stats, spread_history, analytics = process_analytics(df, symbol_a, symbol_b, use_kalman)
                
                # Debug info - show what was generated
                st.info(f"Spread History: {len(spread_history)} data points generated")
                
                if spread_history.empty:
                    st.error("No spread history generated! Trades from both symbols need to overlap in time.")
                    st.info("Collect data for longer (10+ minutes) to ensure both symbols trade simultaneously.")
                    st.stop()
                
                if len(spread_history) < 3:
                    st.error(f"Only {len(spread_history)} spread points - need at least 20 for analysis!")
                    st.info(f"Current: {symbol_a}={len(symbol_a_trades):,} trades, {symbol_b}={len(symbol_b_trades):,} trades")
                    st.stop()
                
                # Metrics row
                st.subheader("📈 Analytics Results")
                col1, col2, col3, col4, col5 = st.columns(5)
                
                with col1:
                    st.metric("Trades", f"{len(df):,}")
                
                with col2:
                    st.metric("Hedge Ratio", f"{stats.hedge_ratio:.4f}")
                
                with col3:
                    st.metric("Correlation", f"{stats.correlation:.3f}")
                
                with col4:
                    zscore_val = stats.zscore if stats else 0
                    zscore_status = "🔥 Strong" if abs(zscore_val) > 2 else "Normal"
                    st.metric("Z-Score", f"{zscore_val:.2f}", delta=zscore_status)
                
                with col5:
                    if stats and stats.is_cointegrated:
                        pval_str = f"p={stats.cointegration_pvalue:.4f}"
                        st.metric("Cointegration", "Yes", delta=pval_str)
                    else:
                        pval = stats.cointegration_pvalue if stats and stats.cointegration_pvalue else "N/A"
                        st.metric("Cointegration", "No", delta=f"p={pval}")
                
                # Current signal
                signal = analytics.get_trading_signal(symbol_a, symbol_b, entry_threshold, exit_threshold)
                signal_map = {
                    'LONG_A_SHORT_B': ('🟢 LONG A / SHORT B', 'signal-long'),
                    'SHORT_A_LONG_B': ('🔴 SHORT A / LONG B', 'signal-short'),
                    'EXIT': ('🟡 EXIT POSITION', 'signal-exit'),
                    'HOLD': ('⚪ HOLD', 'signal-hold')
                }
                text, css = signal_map.get(signal, ('HOLD', 'signal-hold'))
                st.markdown(f'<div class="signal-box {css}">{text}</div>', unsafe_allow_html=True)
                
                # Charts
                tab1, tab2, tab3, tab4 = st.tabs(["📈 Prices", "📊 Spread & Z-Score", "⚙️ Hedge Ratio", "💹 Signals"])
                
                with tab1:
                    fig_price = create_price_chart(df, symbol_a, symbol_b)
                    st.plotly_chart(fig_price, use_container_width=True)
                
                with tab2:
                    fig_spread = create_spread_zscore_chart(spread_history, f"{symbol_a}/{symbol_b}")
                    st.plotly_chart(fig_spread, use_container_width=True)
                
                with tab3:
                    fig_hedge = create_hedge_ratio_chart(analytics, symbol_a, symbol_b)
                    if fig_hedge:
                        st.plotly_chart(fig_hedge, use_container_width=True)
                    else:
                        st.info("Run with Kalman Filter enabled to see hedge ratio evolution")
                
                with tab4:
                    st.subheader("Trading Signals")
                    
                    if len(spread_history) < 20:
                        st.warning(f"⚠️ Only {len(spread_history)} spread points available. Need at least 20 for reliable signals.")
                    else:
                        signals_df = generate_trading_signals(spread_history, entry_threshold, exit_threshold)
                        
                        # Count signals
                        signal_counts = signals_df['signal'].value_counts()
                        col1, col2, col3, col4 = st.columns(4)
                        with col1:
                            st.metric("Long Signals", signal_counts.get('LONG_A_SHORT_B', 0))
                        with col2:
                            st.metric("Short Signals", signal_counts.get('SHORT_A_LONG_B', 0))
                        with col3:
                            st.metric("Exit Signals", signal_counts.get('EXIT', 0))
                        with col4:
                            st.metric("Hold Periods", signal_counts.get('HOLD', 0))
                        
                        # Show Z-score distribution
                        st.subheader("Z-Score Distribution")
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            st.metric("Max Z-Score", f"{spread_history['zscore'].max():.2f}")
                        with col2:
                            st.metric("Min Z-Score", f"{spread_history['zscore'].min():.2f}")
                        with col3:
                            st.metric("Std Dev", f"{spread_history['zscore'].std():.2f}")
                        
                        # Show signal timeline
                        action_signals = signals_df[signals_df['signal'] != 'HOLD']
                        if len(action_signals) > 0:
                            st.dataframe(
                                action_signals,
                                use_container_width=True,
                                height=300
                            )
                        else:
                            st.warning("No trading signals generated. Z-scores never exceeded thresholds.")
                
                # Download results
                st.divider()
                st.subheader("📥 Export Results")
                
                col1, col2 = st.columns(2)
                
                with col1:
                    # Spread history CSV
                    csv = spread_history.to_csv(index=False)
                    st.download_button(
                        "Download Spread History",
                        csv,
                        f"spread_{symbol_a}_{symbol_b}.csv",
                        "text/csv"
                    )
                
                with col2:
                    # Trading signals CSV
                    signals_csv = signals_df.to_csv(index=False)
                    st.download_button(
                        "Download Trading Signals",
                        signals_csv,
                        f"signals_{symbol_a}_{symbol_b}.csv",
                        "text/csv"
                    )
                
            except Exception as e:
                st.error(f"❌ Error: {e}")
                st.exception(e)


if __name__ == "__main__":
    main()
