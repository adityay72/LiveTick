"""
WebSocket Server - Receives live trade data directly from browser
This eliminates file system lag for true real-time streaming
"""

import asyncio
import websockets
import json
from datetime import datetime
from collections import deque
from pathlib import Path
import sys
import pandas as pd

# Add src to path
sys.path.append(str(Path(__file__).parent))

# Import analytics engine
from analytics_realtime import RealTimeAnalytics


class TradeStreamServer:
    """WebSocket server that receives and broadcasts trade data"""
    
    def __init__(self, host='localhost', port=8765, buffer_size=10000):
        self.host = host
        self.port = port
        self.buffer = deque(maxlen=buffer_size)
        self.clients = set()
        self.stats = {
            'total_trades': 0,
            'trades_per_sec': 0,
            'symbols': set(),
            'last_update': None
        }
        
        # Initialize analytics engine
        self.analytics = RealTimeAnalytics(window_size=500, zscore_window=20)
        
    async def register_client(self, websocket):
        """Register a new client (dashboard)"""
        self.clients.add(websocket)
        print(f"✅ Dashboard connected: {websocket.remote_address}")
        
        # Send current buffer to new client
        if self.buffer:
            await websocket.send(json.dumps({
                'type': 'initial',
                'trades': list(self.buffer)[-1000:]  # Last 1000 trades
            }))
    
    async def unregister_client(self, websocket):
        """Unregister a client"""
        self.clients.discard(websocket)
        print(f"❌ Dashboard disconnected: {websocket.remote_address}")
    
    async def handle_collector(self, websocket):
        """Handle incoming data from browser collector"""
        
        # Get path from websocket
        path = websocket.request.path if hasattr(websocket, 'request') else websocket.path
        
        if path == '/collector':
            # This is the browser collector sending data
            print(f"🌐 Collector connected: {websocket.remote_address}")
            
            try:
                async for message in websocket:
                    data = json.loads(message)
                    
                    if data.get('type') == 'trade':
                        # Store trade
                        trade = data['trade']
                        self.buffer.append(trade)
                        
                        # Update stats
                        
                        # Update analytics engine
                        symbol = trade['symbol']
                        price = trade['price']
                        timestamp = pd.to_datetime(trade['ts'])
                        
                        # Normalize symbol to uppercase for consistency
                        symbol_normalized = symbol.upper()
                        self.analytics.add_price(symbol_normalized, price, timestamp)
                        self.stats['total_trades'] += 1
                        self.stats['symbols'].add(trade['symbol'])
                        self.stats['last_update'] = datetime.now().isoformat()
                        
                        # Broadcast to all connected dashboards
                        if self.clients:
                            broadcast_msg = json.dumps({
                                'type': 'trade',
                                'trade': trade
                            })
                            
                            # Send to all clients
                            await asyncio.gather(
                                *[client.send(broadcast_msg) for client in self.clients],
                                return_exceptions=True
                            )
                    
                    elif data.get('type') == 'ping':
                        # Heartbeat
                        await websocket.send(json.dumps({'type': 'pong'}))
            
            except websockets.exceptions.ConnectionClosed:
                print(f"🔌 Collector disconnected: {websocket.remote_address}")
        
        elif path == '/dashboard':
            # This is a dashboard requesting data
            await self.register_client(websocket)
            
            try:
                # Keep connection alive
                async for message in websocket:
                    data = json.loads(message)
                    
                    if data.get('type') == 'get_stats':
                        # Send current stats
                        await websocket.send(json.dumps({
                            'type': 'stats',
                            'stats': {
                                'total_trades': self.stats['total_trades'],
                                'symbols': list(self.stats['symbols']),
                                'buffer_size': len(self.buffer),
                                'connected_clients': len(self.clients),
                                'last_update': self.stats['last_update']
                            }
                        }))
                    
                    
                    elif data.get('type') == 'get_analytics':
                        # Get analytics for specific pair
                        symbol_a = data.get('symbol_a', '').upper()  # Normalize to uppercase
                        symbol_b = data.get('symbol_b', '').upper()
                        use_kalman = data.get('use_kalman', True)
                        
                        if symbol_a and symbol_b:
                            stats = self.analytics.update_pair(symbol_a, symbol_b, use_kalman)
                            signal = self.analytics.get_trading_signal(symbol_a, symbol_b)
                            spread_df = self.analytics.get_spread_history(symbol_a, symbol_b, n=200)
                            
                            # Convert spread_df to JSON-safe format
                            spread_history = []
                            if not spread_df.empty:
                                # Convert timestamps to strings
                                spread_dict = spread_df.to_dict('records')
                                for record in spread_dict:
                                    if 'timestamp' in record:
                                        # Convert timestamp to string
                                        ts = record['timestamp']
                                        if hasattr(ts, 'isoformat'):
                                            record['timestamp'] = ts.isoformat()
                                        else:
                                            record['timestamp'] = str(ts)
                                    spread_history.append(record)
                            
                            # Convert numpy types to native Python for JSON serialization
                            await websocket.send(json.dumps({
                                'type': 'analytics',
                                'pair': f"{symbol_a}/{symbol_b}",
                                'stats': {
                                    'hedge_ratio': float(stats.hedge_ratio) if stats else 0.0,
                                    'spread': float(stats.spread) if stats else 0.0,
                                    'zscore': float(stats.zscore) if stats else 0.0,
                                    'correlation': float(stats.correlation) if stats else 0.0,
                                    'is_cointegrated': bool(stats.is_cointegrated) if stats else False,
                                    'cointegration_pvalue': float(stats.cointegration_pvalue) if stats and stats.cointegration_pvalue else None,
                                    'signal': str(signal)
                                },
                                'spread_history': spread_history
                            }))
                    elif data.get('type') == 'get_buffer':
                        # Send current buffer
                        await websocket.send(json.dumps({
                            'type': 'buffer',
                            'trades': list(self.buffer)
                        }))
            
            except websockets.exceptions.ConnectionClosed:
                pass
            finally:
                await self.unregister_client(websocket)
        
        else:
            # Unknown path
            await websocket.close()
    
    async def start(self):
        """Start the WebSocket server"""
        print("="*70)
        print("🚀 TRADE STREAM SERVER")
        print("="*70)
        print(f"📡 Listening on: ws://{self.host}:{self.port}")
        print(f"🌐 Collector endpoint: ws://{self.host}:{self.port}/collector")
        print(f"📊 Dashboard endpoint: ws://{self.host}:{self.port}/dashboard")
        print(f"💾 Buffer size: {self.buffer.maxlen:,} trades")
        print("="*70)
        print("\n⏳ Waiting for connections...\n")
        
        # Use newer websockets API without compression for compatibility
        async with websockets.serve(
            self.handle_collector, 
            self.host, 
            self.port,
            compression=None  # Disable compression for better compatibility
        ):
            await asyncio.Future()  # Run forever


def main():
    """Main entry point"""
    server = TradeStreamServer(
        host='localhost',
        port=8765,
        buffer_size=50000  # Keep last 50k trades in memory
    )
    
    try:
        asyncio.run(server.start())
    except KeyboardInterrupt:
        print("\n\n✅ Server stopped")


if __name__ == "__main__":
    main()
