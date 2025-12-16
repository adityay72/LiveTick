"""
Real-Time Pairs Trading Stream
- Live price monitoring with dual-axis charts
- Smooth updates (no page refresh)
- Optimized for BTC/ETH viewing (different price scales)

Run: streamlit run app_pairs_trading.py

Note: For full analytics (Z-score, signals, etc.), use analytics_offline.py
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
import time
from datetime import datetime
from collections import deque
import threading
import sys
from pathlib import Path
import numpy as np

# WebSocket client
try:
    import websockets
    import asyncio
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False

# Add src to path
sys.path.append(str(Path(__file__).parent))
from src.utils import normalize_dataframe

# Page config
st.set_page_config(
    page_title="⚡ Pairs Trading - Live",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# CSS for smooth animations
st.markdown("""
<style>
    .main-header {
        font-size: 2.8rem;
        font-weight: 900;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 50%, #f093fb 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    .live-pulse {
        display: inline-block;
        width: 14px;
        height: 14px;
        background: linear-gradient(135deg, #10b981 0%, #059669 100%);
        border-radius: 50%;
        animation: pulse 1.5s infinite;
        box-shadow: 0 0 15px #10b981;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; transform: scale(1); }
        50% { opacity: 0.5; transform: scale(1.2); }
    }
    .stPlotlyChart { margin-top: -20px; }
</style>
""", unsafe_allow_html=True)


class WebSocketBridge:
    """Bridge for WebSocket with analytics"""
    
    def __init__(self, server_url='ws://localhost:8765/dashboard'):
        self.server_url = server_url
        self.buffer = deque(maxlen=10000)
        self.connected = False
        self.running = False
        self.stats = {
            'total_trades': 0,
            'last_update': None
        }
        # Analytics cache
        self.analytics_cache = {}
        self.spread_history = {}
        self.thread = None
        
    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._run_async_loop, daemon=True)
        self.thread.start()
    
    def stop(self):
        self.running = False
    
    def _run_async_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self._connect_and_receive())
    
    async def _connect_and_receive(self):
        try:
            async with websockets.connect(self.server_url) as websocket:
                self.connected = True
                await websocket.send(json.dumps({'type': 'get_buffer'}))
                
                while self.running:
                    try:
                        message = await asyncio.wait_for(websocket.recv(), timeout=1.0)
                        data = json.loads(message)
                        
                        if data['type'] == 'trade':
                            trade = data['trade']
                            self.buffer.append(trade)
                            self.stats['total_trades'] += 1
                            self.stats['last_update'] = datetime.now()
                        
                        elif data['type'] in ['initial', 'buffer']:
                            for trade in data.get('trades', []):
                                self.buffer.append(trade)
                            self.stats['total_trades'] = len(self.buffer)
                        
                        elif data['type'] == 'analytics':
                            # Cache analytics results
                            pair = data['pair']
                            self.analytics_cache[pair] = data['stats']
                            self.spread_history[pair] = data['spread_history']
                    
                    except asyncio.TimeoutError:
                        continue
                    except Exception as e:
                        break
        except Exception as e:
            pass
        finally:
            self.connected = False
    
    async def request_analytics(self, symbol_a: str, symbol_b: str, use_kalman: bool = True):
        """Request analytics update from server"""
        if not self.connected:
            return
        
        try:
            async with websockets.connect(self.server_url) as ws:
                await ws.send(json.dumps({
                    'type': 'get_analytics',
                    'symbol_a': symbol_a,
                    'symbol_b': symbol_b,
                    'use_kalman': use_kalman
                }))
                
                # Wait for response
                response = await asyncio.wait_for(ws.recv(), timeout=2.0)
                data = json.loads(response)
                
                if data['type'] == 'analytics':
                    pair = data['pair']
                    self.analytics_cache[pair] = data['stats']
                    self.spread_history[pair] = data['spread_history']
        except:
            pass
    
    def get_dataframe(self):
        if not self.buffer:
            return pd.DataFrame()
        df = pd.DataFrame(list(self.buffer))
        df = normalize_dataframe(df)
        return df


def create_price_chart_smooth(df: pd.DataFrame, symbols: list, window=200):
    """
    Create dual-axis price chart for BTC and ETH
    Separate Y-axes to handle different price scales (BTC ~80k, ETH ~3k)
    """
    if df.empty:
        fig = go.Figure()
        fig.update_layout(
            title="Waiting for data...",
            template='plotly_dark',
            height=450
        )
        return fig
    
    # Create figure with secondary y-axis
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    
    colors = {
        'BTCUSDT': '#10b981',  # Green
        'ETHUSDT': '#3b82f6',  # Blue
        'BNBUSDT': '#f59e0b',  # Orange
    }
    
    # Separate data by symbol type
    btc_symbols = [s for s in symbols if 'BTC' in s.upper()]
    eth_symbols = [s for s in symbols if 'ETH' in s.upper()]
    other_symbols = [s for s in symbols if s not in btc_symbols and s not in eth_symbols]
    
    # Plot BTC on primary Y-axis (left)
    for symbol in btc_symbols:
        symbol_data = df[df['symbol'] == symbol].tail(window)
        if not symbol_data.empty:
            fig.add_trace(
                go.Scatter(
                    x=symbol_data['datetime'],
                    y=symbol_data['price'],
                    mode='lines',
                    name=symbol.upper(),
                    line=dict(color=colors.get(symbol.upper(), '#10b981'), width=3),
                    hovertemplate='%{y:$,.2f}<extra></extra>'
                ),
                secondary_y=False
            )
    
    # Plot ETH on secondary Y-axis (right)
    for symbol in eth_symbols:
        symbol_data = df[df['symbol'] == symbol].tail(window)
        if not symbol_data.empty:
            fig.add_trace(
                go.Scatter(
                    x=symbol_data['datetime'],
                    y=symbol_data['price'],
                    mode='lines',
                    name=symbol.upper(),
                    line=dict(color=colors.get(symbol.upper(), '#3b82f6'), width=3),
                    hovertemplate='%{y:$,.2f}<extra></extra>'
                ),
                secondary_y=True
            )
    
    # Plot others on primary axis
    for symbol in other_symbols:
        symbol_data = df[df['symbol'] == symbol].tail(window)
        if not symbol_data.empty:
            fig.add_trace(
                go.Scatter(
                    x=symbol_data['datetime'],
                    y=symbol_data['price'],
                    mode='lines',
                    name=symbol.upper(),
                    line=dict(color=colors.get(symbol.upper(), '#f59e0b'), width=2.5),
                    hovertemplate='%{y:$,.2f}<extra></extra>'
                ),
                secondary_y=False
            )
    
    # Set axis titles with clear labels
    fig.update_xaxes(
        title_text="Time",
        showgrid=True,
        gridcolor='rgba(255,255,255,0.1)',
        gridwidth=0.5
    )
    fig.update_yaxes(
        title_text="<b style='color:#10b981'>BTC</b> Price (USD)",
        secondary_y=False,
        showgrid=True,
        gridcolor='rgba(16,185,129,0.2)',
        gridwidth=0.5,
        tickformat='$,.0f'
    )
    fig.update_yaxes(
        title_text="<b style='color:#3b82f6'>ETH</b> Price (USD)",
        secondary_y=True,
        showgrid=False,
        tickformat='$,.0f'
    )
    
    fig.update_layout(
        title="Live Prices - Dual Axis View (BTC Left, ETH Right)",
        template='plotly_dark',
        height=450,
        hovermode='x unified',
        showlegend=True,
        legend=dict(
            x=0.01,
            y=0.99,
            bgcolor='rgba(0,0,0,0.8)',
            bordercolor='rgba(255,255,255,0.3)',
            borderwidth=1,
            font=dict(size=12)
        ),
        margin=dict(l=0, r=0, t=50, b=0)
    )
    
    return fig




def main():
    # Header
    st.markdown('<div class="main-header">📊 Live Pairs Trading Stream</div>', unsafe_allow_html=True)
    st.caption("Real-time price monitoring for cryptocurrency pairs")
    
    # Initialize
    if 'bridge' not in st.session_state:
        st.session_state.bridge = None
    if 'auto_refresh' not in st.session_state:
        st.session_state.auto_refresh = True
    
    # Sidebar
    with st.sidebar:
        st.header("⚙️ Connection")
        
        server_url = st.text_input(
            "WebSocket Server",
            value="ws://localhost:8765/dashboard"
        )
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("🟢 Connect", use_container_width=True):
                st.session_state.bridge = WebSocketBridge(server_url)
                st.session_state.bridge.start()
                time.sleep(0.5)
                st.rerun()
        
        with col2:
            if st.button("🔴 Stop", use_container_width=True):
                if st.session_state.bridge:
                    st.session_state.bridge.stop()
                st.session_state.bridge = None
                st.rerun()
        
        st.divider()
        
        st.subheader("🎛️ Display Settings")
        refresh_rate = st.slider("Refresh Rate (seconds)", 0.5, 5.0, 1.0, 0.5)
        window_size = st.slider("Chart Window (trades)", 50, 500, 200, 50)
        
        st.divider()
        
        st.session_state.auto_refresh = st.checkbox("🔄 Auto Refresh", value=True)
        
        st.divider()
        
        st.caption("💡 **For Analytics:** Use `analytics_offline.py` with downloaded NDJSON files")
    
    # Main content
    if not st.session_state.bridge:
        st.info("### 👈 Connect to WebSocket server in sidebar")
        
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("""
            **Setup:**
            1. Start server: `python websocket_server.py`
            2. Open collector: `binance_live_stream.html`
            3. Enter symbols (e.g., `btcusdt,ethusdt`)
            4. Click "Start Live Stream"
            5. Click "Connect" in sidebar
            """)
        with col2:
            st.markdown("""
            **What You'll See:**
            - ⚡ Live price updates (dual-axis chart)
            - 📊 BTC on left axis, ETH on right
            - 🔄 Smooth updates (no page refresh)
            - 📈 Real-time trade counter
            
            **For Full Analytics:**
            - Use offline dashboard instead
            - Upload NDJSON file from collector
            """)
        
        return
    
    bridge = st.session_state.bridge
    
    # Status Row
    status_col1, status_col2, status_col3 = st.columns([1, 2, 1])
    with status_col1:
        if bridge.connected:
            st.markdown('<div class="live-pulse"></div> <b>LIVE</b>', unsafe_allow_html=True)
        else:
            st.markdown('🔴 <b>CONNECTING...</b>', unsafe_allow_html=True)
    
    with status_col2:
        if bridge.stats['last_update']:
            time_str = bridge.stats['last_update'].strftime('%H:%M:%S')
            st.markdown(f"Last Update: **{time_str}** • Total Trades: **{bridge.stats['total_trades']:,}**")
    
    with status_col3:
        # Show symbols being tracked
        df_temp = bridge.get_dataframe()
        if not df_temp.empty:
            symbols = df_temp['symbol'].unique()
            st.markdown(f"**Symbols:** {', '.join([s.upper() for s in symbols])}")
    
    # Get data
    df = bridge.get_dataframe()
    
    if df.empty:
        st.warning("⏳ Waiting for trade data...")
        if st.session_state.auto_refresh:
            time.sleep(refresh_rate)
            st.rerun()
        return
    
    # Get available symbols
    symbols_available = df['symbol'].unique().tolist()
    
    # Live Chart
    st.subheader("📈 Live Price Chart")
    fig = create_price_chart_smooth(df, symbols_available, window=window_size)
    st.plotly_chart(fig, use_container_width=True)
    
    # Trade Statistics
    st.subheader("📊 Trade Statistics")
    
    cols = st.columns(len(symbols_available))
    for i, symbol in enumerate(symbols_available):
        with cols[i]:
            symbol_data = df[df['symbol'] == symbol]
            if not symbol_data.empty:
                latest_price = symbol_data.iloc[-1]['price']
                trade_count = len(symbol_data)
                
                # Price change
                if len(symbol_data) > 1:
                    first_price = symbol_data.iloc[0]['price']
                    price_change = ((latest_price - first_price) / first_price) * 100
                else:
                    price_change = 0
                
                st.metric(
                    label=symbol.upper(),
                    value=f"${latest_price:,.2f}",
                    delta=f"{price_change:+.2f}%"
                )
                st.caption(f"{trade_count:,} trades")
    
    # Auto-refresh
    if st.session_state.auto_refresh:
        time.sleep(refresh_rate)
        st.rerun()


if __name__ == "__main__":
    if not WEBSOCKETS_AVAILABLE:
        st.error("❌ websockets library not installed. Run: `pip install websockets`")
    else:
        main()

