"""
Streamlit Real-Time Dashboard with WebSocket Bridge
This uses a background thread to receive WebSocket data
Run: streamlit run app_websocket.py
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
    page_title="⚡ WebSocket Live",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        background: linear-gradient(135deg, #f59e0b 0%, #dc2626 50%, #7c3aed 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .live-pulse {
        display: inline-block;
        width: 16px;
        height: 16px;
        background: #10b981;
        border-radius: 50%;
        animation: pulse 1s infinite;
        box-shadow: 0 0 20px #10b981;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; transform: scale(1); }
        50% { opacity: 0.6; transform: scale(1.3); }
    }
    .metric-card {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        padding: 1rem;
        border-radius: 10px;
        border: 1px solid #334155;
    }
</style>
""", unsafe_allow_html=True)


class WebSocketBridge:
    """Bridge between WebSocket and Streamlit using threading"""
    
    def __init__(self, server_url='ws://localhost:8765/dashboard'):
        self.server_url = server_url
        self.buffer = deque(maxlen=10000)
        self.connected = False
        self.running = False
        self.stats = {
            'total_trades': 0,
            'last_update': None
        }
        self.thread = None
        
    def start(self):
        """Start the WebSocket thread"""
        if self.running:
            return
        
        self.running = True
        self.thread = threading.Thread(target=self._run_async_loop, daemon=True)
        self.thread.start()
    
    def stop(self):
        """Stop the WebSocket thread"""
        self.running = False
    
    def _run_async_loop(self):
        """Run async event loop in thread"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self._connect_and_receive())
    
    async def _connect_and_receive(self):
        """Connect to WebSocket and receive data"""
        try:
            async with websockets.connect(self.server_url) as websocket:
                self.connected = True
                
                # Request initial buffer
                await websocket.send(json.dumps({'type': 'get_buffer'}))
                
                # Receive loop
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
                            trades = data.get('trades', [])
                            for trade in trades:
                                self.buffer.append(trade)
                            self.stats['total_trades'] = len(self.buffer)
                    
                    except asyncio.TimeoutError:
                        continue
                    except Exception as e:
                        break
        
        except Exception as e:
            pass
        finally:
            self.connected = False
    
    def get_dataframe(self):
        """Get current buffer as DataFrame"""
        if not self.buffer:
            return pd.DataFrame()
        
        df = pd.DataFrame(list(self.buffer))
        df = normalize_dataframe(df)
        return df


def create_chart(df: pd.DataFrame, symbol: str, window=300):
    """Create price chart with volume"""
    if df.empty:
        return go.Figure()
    
    symbol_data = df[df['symbol'] == symbol].copy()
    if symbol_data.empty:
        return go.Figure()
    
    symbol_data = symbol_data.sort_values('datetime').tail(window)
    
    # Calculate SMA
    if len(symbol_data) >= 20:
        symbol_data['sma_20'] = symbol_data['price'].rolling(20).mean()
    
    # Create subplots
    fig = make_subplots(
        rows=2, cols=1,
        row_heights=[0.7, 0.3],
        vertical_spacing=0.05,
        subplot_titles=(f'{symbol} Price', 'Volume')
    )
    
    # Price
    fig.add_trace(
        go.Scatter(
            x=symbol_data['datetime'],
            y=symbol_data['price'],
            mode='lines',
            name='Price',
            line=dict(color='#10b981', width=2)
        ),
        row=1, col=1
    )
    
    # SMA
    if 'sma_20' in symbol_data.columns:
        fig.add_trace(
            go.Scatter(
                x=symbol_data['datetime'],
                y=symbol_data['sma_20'],
                mode='lines',
                name='SMA(20)',
                line=dict(color='#f59e0b', width=1, dash='dash')
            ),
            row=1, col=1
        )
    
    # Volume
    qty_col = 'quantity' if 'quantity' in symbol_data.columns else 'size'
    if qty_col in symbol_data.columns:
        fig.add_trace(
            go.Bar(
                x=symbol_data['datetime'],
                y=symbol_data[qty_col],
                name='Volume',
                marker=dict(color='#3b82f6', opacity=0.6)
            ),
            row=2, col=1
        )
    
    fig.update_layout(
        template='plotly_dark',
        height=550,
        margin=dict(l=0, r=0, t=30, b=0),
        showlegend=True,
        hovermode='x unified'
    )
    
    return fig


def main():
    # Header
    st.markdown('<div class="main-header">⚡ WebSocket Live Stream</div>', unsafe_allow_html=True)
    
    # Initialize session state
    if 'bridge' not in st.session_state:
        st.session_state.bridge = None
    if 'auto_refresh' not in st.session_state:
        st.session_state.auto_refresh = True
    
    # Control bar
    col1, col2, col3, col4, col5 = st.columns([3, 1, 1, 1, 1])
    
    with col1:
        server_url = st.text_input(
            "WebSocket Server",
            value="ws://localhost:8765/dashboard",
            label_visibility="collapsed",
            placeholder="ws://localhost:8765/dashboard"
        )
    
    with col2:
        refresh_rate = st.selectbox(
            "Refresh",
            [0.5, 1.0, 2.0, 5.0],
            index=1,
            format_func=lambda x: f"{x}s"
        )
    
    with col3:
        if st.button("🟢 Connect", use_container_width=True):
            if not WEBSOCKETS_AVAILABLE:
                st.error("websockets library not installed!")
                st.code("pip install websockets")
            else:
                st.session_state.bridge = WebSocketBridge(server_url)
                st.session_state.bridge.start()
                time.sleep(0.5)  # Give it time to connect
                st.rerun()
    
    with col4:
        if st.button("🔴 Stop", use_container_width=True):
            if st.session_state.bridge:
                st.session_state.bridge.stop()
            st.session_state.bridge = None
            st.rerun()
    
    with col5:
        st.session_state.auto_refresh = st.checkbox("🔄 Auto", value=True)
    
    # Check if connected
    if not st.session_state.bridge:
        st.markdown('<div style="margin-top:2rem"></div>', unsafe_allow_html=True)
        
        st.info("### 📋 Setup Instructions")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.markdown("""
            **1️⃣ Start Server**
            ```bash
            python websocket_server.py
            ```
            Should show:
            - ✅ Listening on ws://localhost:8765
            """)
        
        with col2:
            st.markdown("""
            **2️⃣ Start Collector**
            - Open: `collectors/binance_live_stream.html`
            - Enter symbols: btcusdt,ethusdt
            - Click: ⚡ Start Live Stream
            """)
        
        with col3:
            st.markdown("""
            **3️⃣ Connect Dashboard**
            - Click 🟢 Connect above
            - Data will stream instantly!
            - < 100ms latency ⚡
            """)
        
        st.divider()
        
        st.markdown("""
        ### ⚡ Why WebSocket is Better
        
        | Feature | File-Based | WebSocket Direct |
        |---------|------------|------------------|
        | **Latency** | 10-12 seconds | < 100ms |
        | **Updates** | Every 10s | Continuous |
        | **Smoothness** | Choppy | Silky smooth |
        | **CPU** | Higher | Lower |
        | **Disk I/O** | Heavy | Zero |
        
        🔥 **120X FASTER** with WebSocket direct streaming!
        """)
        
        return
    
    # Connected - show status
    bridge = st.session_state.bridge
    
    status_col1, status_col2 = st.columns([1, 3])
    
    with status_col1:
        if bridge.connected:
            st.markdown('<div class="live-pulse"></div> <b>LIVE</b>', unsafe_allow_html=True)
        else:
            st.markdown('🔴 <b>CONNECTING...</b>', unsafe_allow_html=True)
    
    with status_col2:
        if bridge.stats['last_update']:
            time_str = bridge.stats['last_update'].strftime('%H:%M:%S')
            st.markdown(f"Last update: **{time_str}** • Total: **{bridge.stats['total_trades']:,}** trades")
    
    # Get data
    df = bridge.get_dataframe()
    
    if df.empty:
        st.warning("⏳ Waiting for data... Make sure collector is running and streaming!")
        
        with st.expander("🔍 Troubleshooting"):
            st.markdown("""
            **No data appearing?**
            
            1. ✅ Check server is running: `python websocket_server.py`
            2. ✅ Check collector browser shows "✅ Connected to Python server!"
            3. ✅ Check collector shows "Trades Sent" increasing
            4. ✅ Refresh this page (F5)
            """)
    else:
        # Metrics
        symbols = df['symbol'].unique()
        
        cols = st.columns(len(symbols) + 1)
        
        with cols[0]:
            st.metric("Total Trades", f"{len(df):,}")
        
        for i, symbol in enumerate(symbols, 1):
            symbol_data = df[df['symbol'] == symbol]
            latest_price = symbol_data['price'].iloc[-1]
            
            # Price change
            if len(symbol_data) > 1:
                prev_price = symbol_data['price'].iloc[-2]
                change_pct = ((latest_price - prev_price) / prev_price * 100)
            else:
                change_pct = 0
            
            with cols[i]:
                st.metric(
                    symbol.upper(),
                    f"${latest_price:,.2f}",
                    f"{change_pct:+.3f}%"
                )
        
        # Charts
        tabs = st.tabs([f"📈 {symbol.upper()}" for symbol in symbols])
        
        for i, symbol in enumerate(symbols):
            with tabs[i]:
                fig = create_chart(df, symbol)
                st.plotly_chart(fig, use_container_width=True)
                
                # Stats
                symbol_data = df[df['symbol'] == symbol]
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("Trades", f"{len(symbol_data):,}")
                with col2:
                    st.metric("Min", f"${symbol_data['price'].min():,.2f}")
                with col3:
                    st.metric("Max", f"${symbol_data['price'].max():,.2f}")
                with col4:
                    qty_col = 'quantity' if 'quantity' in symbol_data.columns else 'size'
                    if qty_col in symbol_data.columns:
                        st.metric("Volume", f"{symbol_data[qty_col].sum():.4f}")
        
        # Recent trades
        with st.expander("📋 Recent Trades"):
            recent = df.tail(50).sort_values('datetime', ascending=False)
            display_cols = ['datetime', 'symbol', 'price']
            qty_col = 'quantity' if 'quantity' in recent.columns else 'size'
            if qty_col in recent.columns:
                display_cols.append(qty_col)
            st.dataframe(recent[display_cols], use_container_width=True, height=300)
    
    # Auto-refresh
    if st.session_state.auto_refresh:
        time.sleep(refresh_rate)
        st.rerun()


if __name__ == "__main__":
    if not WEBSOCKETS_AVAILABLE:
        st.error("### websockets library required!")
        st.code("pip install websockets")
        st.stop()
    
    main()
