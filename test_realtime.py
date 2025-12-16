"""
Quick Real-Time Test Runner
This script helps you test the real-time pipeline step by step
"""

import webbrowser
import subprocess
import sys
from pathlib import Path
import time

def print_header(text):
    print("\n" + "="*70)
    print(f"  {text}")
    print("="*70)

def wait_for_user(prompt="Press Enter to continue..."):
    input(f"\n{prompt}")

print_header("🧪 REAL-TIME PIPELINE TEST")

print("""
This will help you test the complete automated pipeline:

1. ✅ Open Auto-Save Collector in browser
2. ✅ Launch Folder Watch dashboard
3. ✅ Guide you through testing

Let's go! 🚀
""")

wait_for_user()

# Step 1: Open Collector
print_header("Step 1: Opening Auto-Save Collector")

collector_path = Path("collectors/binance_auto_save.html").absolute()
if collector_path.exists():
    webbrowser.open(str(collector_path))
    print(f"✅ Opened collector in browser")
    print(f"   Location: {collector_path}")
else:
    print(f"❌ Collector not found at: {collector_path}")
    sys.exit(1)

print("""
📋 In the browser window that just opened:

1. Enter symbols: btcusdt,ethusdt
2. Set interval: 10 seconds
3. Click: 🟢 Start Auto-Save

You should see:
✅ "🔴 LIVE - Collecting & Auto-Saving"
✅ "Buffered: [number]" (increasing)
✅ "Next save in: [countdown]"
✅ WebSocket connected messages

""")

wait_for_user("✅ Done? Press Enter when collector is running...")

# Step 2: Wait for first file
print_header("Step 2: Waiting for First Auto-Save")

downloads = Path.home() / "Downloads"
print(f"\n📁 Watching folder: {downloads}")
print("⏳ Waiting for first file to appear (max 10 seconds)...")

found = False
for i in range(15):
    files = list(downloads.glob("ticks_*.ndjson"))
    if files:
        latest = max(files, key=lambda f: f.stat().st_mtime)
        print(f"\n✅ Found file: {latest.name}")
        print(f"   Size: {latest.stat().st_size:,} bytes")
        found = True
        break
    print(f"   Checking... ({i+1}/15)")
    time.sleep(1)

if not found:
    print("\n❌ No file found. Possible issues:")
    print("   - Collector not started")
    print("   - Auto-save not enabled")
    print("   - Files going to different folder")
    print("\n💡 Check browser console for errors")
    wait_for_user("Fix the issue and press Enter to continue...")

# Step 3: Launch Dashboard
print_header("Step 3: Launching Folder Watch Dashboard")

print("""
📊 Starting Streamlit dashboard...
   Browser will open at: http://localhost:8501

⏳ Please wait for dashboard to load...
""")

# Launch in background so we can continue
process = subprocess.Popen(
    [sys.executable, "-m", "streamlit", "run", "app_folder_watch.py"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE
)

print("✅ Dashboard starting...")
time.sleep(5)  # Give it time to start

print("""
📋 In the dashboard that just opened:

1. Select "Downloads" from Quick Select dropdown
2. Verify pattern: ticks_*.ndjson
3. Click: 🟢 Start

You should see:
✅ "📁 Monitoring: Downloads"
✅ Current file name displayed
✅ Trade metrics (Total, BTC, ETH)
✅ Price charts
""")

wait_for_user("✅ Done? Press Enter when dashboard is running...")

# Step 4: Monitor
print_header("Step 4: Testing Real-Time Updates")

print("""
🔄 Now let's watch the automation work!

Watch BOTH windows:

🌐 Browser (Collector):
   - Countdown: 10 → 9 → 8 → ... → 0
   - Message: "✅ Auto-saved [N] trades"
   - New countdown starts

📊 Dashboard (Folder Watch):
   - Message: "🆕 Loaded new file: ticks_..."
   - Metrics update
   - Charts refresh
   - "Files Loaded" count increases

⏱️ Expected timing:
   - Every 10s: New file created
   - 2s later: Dashboard loads it
   - Total lag: 10-12 seconds

Let it run for 1-2 minutes to see several updates...
""")

wait_for_user("Press Enter when you've seen it update a few times...")

# Step 5: Verify
print_header("Step 5: Verification")

print("\n🧪 Let's verify everything worked:")

# Check files
files = list(downloads.glob("ticks_*.ndjson"))
if files:
    print(f"\n✅ Files created: {len(files)}")
    print(f"   Latest: {max(files, key=lambda f: f.stat().st_mtime).name}")
else:
    print("\n❌ No files found!")

print("""
📋 Checklist - Did you see:

Collector:
□ Live status with pulsing indicator
□ Trades accumulating in buffer
□ Auto-save countdown
□ "✅ Auto-saved" messages every 10s
□ Files in Downloads folder

Dashboard:
□ Folder monitoring active
□ Current file name displayed
□ Trade counts and metrics
□ BTC and ETH prices with % changes
□ Live charts updating
□ "🆕 Loaded new file" notifications

Integration:
□ New file appears → Dashboard updates (10-12s lag)
□ No manual clicks needed
□ Runs continuously without errors
""")

wait_for_user("Press Enter when you've checked everything...")

# Summary
print_header("🎉 TEST COMPLETE!")

if len(files) >= 3:
    print("""
✅ SUCCESS! Your real-time pipeline is working!

What you've achieved:
✅ Browser collector auto-saving every 10s
✅ Python dashboard auto-detecting new files
✅ Complete automation with ~10-12s lag
✅ Zero manual intervention required

🚀 You can now:
- Let it run for hours/days
- Add more symbols
- Analyze collected data
- Import to database for deeper analysis

📚 Read more:
- SOLUTION.md - Complete workflow guide
- VISUAL_GUIDE.md - Diagrams and explanations
- TESTING_GUIDE.md - Detailed testing procedures
""")
else:
    print("""
⚠️ Partial Success

The components are set up but may need adjustment:
- Make sure collector is still running
- Verify dashboard is monitoring correct folder
- Check both windows for error messages

💡 Tips:
- Restart collector if needed
- Restart dashboard monitoring (Stop → Start)
- Check TESTING_GUIDE.md for troubleshooting
""")

print("""
🛑 To stop everything:
1. Browser: Click "🔴 Stop" button
2. Dashboard: Click "🔴 Stop" button  
3. Close both windows when done
""")

print("\n" + "="*70)
print("Thank you for testing! 🙏")
print("="*70)
