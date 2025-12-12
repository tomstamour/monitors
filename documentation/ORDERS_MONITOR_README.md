# Orders Monitor - IBKR Orders and Trades Tracking

**Version**: 1.1
**Created**: December 3, 2025
**Last Updated**: December 4, 2025
**Author**: Claude (Anthropic)

## Overview

The Orders Monitor is a specialized real-time monitoring script that displays IBKR orders and trades in formatted tables. Unlike the Account Monitor which focuses on positions and P&L, this script tracks:

- **Open Orders** - Currently active orders waiting to be filled
- **Completed Orders** - Historical filled and cancelled orders
- **Executions** - Individual trade fills with commission details

## Features

- ✅ **Three-Table Display** - Shows open, completed, and execution data simultaneously
- ✅ **Configurable Time Window** - View 1-168 hours (7 days) of order history
- ✅ **Real-Time Updates** - Refreshes every 3 seconds (configurable)
- ✅ **Placement & Completion Times** - Full timeline for each order
- ✅ **Direct Account Input** - Enter account numbers directly (e.g., U22541307, DUK106239)
- ✅ **Cancelled Order Support** - Captures cancelled unfilled orders via event handlers
- ✅ **Debug Logging** - Optional file-based logging for troubleshooting (--log option)
- ✅ **Order Type Support** - MKT, LMT, PEG MID, STP, STP LMT
- ✅ **Status Tracking** - All order states from submission to completion
- ✅ **Commission & P&L** - Shows realized P&L and commissions per execution
- ✅ **Graceful Error Handling** - Continues running on transient errors

## Installation

### Dependencies

```bash
pip3 install ib_insync pandas tabulate
```

### Quick Start

1. Ensure IB Gateway or TWS is running
2. Run the script directly:

```bash
cd /home/tom/Documents/ibkr_scripts/monitors
./Orders_monitor.py --account U22541307  # Live account
./Orders_monitor.py --account DUK106239 --port 4002  # Paper account
```

## Usage

### Basic Usage

```bash
# Default: 24 hours history, 3 second refresh, port 4001 (live)
./Orders_monitor.py --account U22541307

# With debug logging
./Orders_monitor.py --account U22541307 --log logs/orders_debug.log

# Paper trading account (port 4002)
./Orders_monitor.py --account DUK106239 --port 4002

# 48 hours of history
./Orders_monitor.py --account U18283054 --past-time 48

# Custom refresh interval (5 seconds)
./Orders_monitor.py --account U22541307 --interval 5

# Maximum history window (7 days)
./Orders_monitor.py --account U18283054 --past-time 168
```

### Command-Line Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--account` | Required | - | IBKR account number (e.g., U22541307, DUK106239) |
| `--port` | Optional | 4001 | IB Gateway port (4001=live, 4002=paper) |
| `--client-id` | Optional | 206 | Unique client ID for connection |
| `--interval` | Optional | 3 | Refresh interval in seconds |
| `--past-time` | Optional | 24 | Historical time window (1-168 hours) |
| `--log` | Optional | None | Debug log file path (e.g., logs/orders.log) |

### Port Guide

| Port | Service | Type |
|------|---------|------|
| 4001 | IB Gateway | Live Trading |
| 4002 | IB Gateway | Paper Trading |
| 7496 | TWS | Live Trading |
| 7497 | TWS | Paper Trading |

## Output Format

### Table 1: Open Orders

Shows currently active orders waiting execution.

```
====================================================================================================
OPEN ORDERS - 2025-12-03 15:30:45 (Account: U18283054)
====================================================================================================
+-----------+--------+--------+-----+------------+-------------+------------+--------+-----------+----------+
| Order ID  | Symbol | Action | Qty | Order Type | Limit Price | Status     | Filled | Remaining | Avg Price|
+-----------+--------+--------+-----+------------+-------------+------------+--------+-----------+----------+
| 35        | TSLA   | BUY    | 10  | LMT        | $250.00     | Submitted  | 0      | 10        | $0.00    |
| 36        | NVDA   | SELL   | 5   | PEG MID    | PEG MID     | PreSubmit  | 0      | 5         | $0.00    |
+-----------+--------+--------+-----+------------+-------------+------------+--------+-----------+----------+
2 open orders found
```

### Table 2: Completed Orders

Shows historical orders (filled/cancelled) within the time window.

```
====================================================================================================
COMPLETED ORDERS (Last 24 Hours) - 2025-12-03 15:30:45
====================================================================================================
+-----------+--------+--------+-----+------------+-------------+-----------+--------+-----------+---------------------+---------------------+
| Order ID  | Symbol | Action | Qty | Order Type | Limit Price | Status    | Filled | Avg Price | Placed At           | Completed At        |
+-----------+--------+--------+-----+------------+-------------+-----------+--------+-----------+---------------------+---------------------+
| 33        | TSLA   | BUY    | 10  | LMT        | $248.50     | Filled    | 10     | $248.52   | 2025-12-03 14:20:05 | 2025-12-03 14:22:10 |
| 32        | OKLO   | SELL   | 50  | MKT        | MKT         | Filled    | 50     | $12.35    | 2025-12-03 12:15:30 | 2025-12-03 12:15:33 |
| 31        | RYCEY  | BUY    | 100 | LMT        | $6.45       | Cancelled | 0      | $0.00     | 2025-12-02 16:30:00 | 2025-12-02 17:45:22 |
+-----------+--------+--------+-----+------------+-------------+-----------+--------+-----------+---------------------+---------------------+
3 completed orders in last 24 hours
```

### Table 3: Executions

Shows individual trade fills with commissions and realized P&L.

```
====================================================================================================
EXECUTIONS (Last 24 Hours) - 2025-12-03 15:30:45
====================================================================================================
+------------+-----------+--------+---------------------+------+--------+----------+------------+--------------+
| Exec ID    | Order ID  | Symbol | Time                | Side | Shares | Price    | Commission | Realized P&L |
+------------+-----------+--------+---------------------+------+--------+----------+------------+--------------+
| 0000e1a7.1 | 33        | TSLA   | 2025-12-03 14:22:10 | BOT  | 10     | $248.52  | $1.00      | $0.00        |
| 0000e1a6.1 | 32        | OKLO   | 2025-12-03 12:15:33 | SLD  | 50     | $12.35   | $1.00      | +$125.50     |
+------------+-----------+--------+---------------------+------+--------+----------+------------+--------------+
2 executions in last 24 hours

REFRESH INTERVAL: 3 seconds | HISTORY WINDOW: 24 hours (max: 168h) | Press Ctrl+C to stop
====================================================================================================
```

## Order Statuses

### Active Statuses (Shown in Open Orders)
- **PendingSubmit** - Order pending submission to exchange
- **ApiPending** - Pending API validation
- **PreSubmitted** - Order pre-submitted
- **Submitted** - Order submitted to exchange

### Terminal Statuses (Shown in Completed Orders)
- **Filled** - Order completely filled
- **Cancelled** - Order cancelled by user/system
- **ApiCancelled** - Cancelled via API
- **Inactive** - Order deactivated/expired

## Time Window Behavior

The `--past-time` parameter controls how far back to look for completed orders and executions:

| Value | Description | Use Case |
|-------|-------------|----------|
| 1 | Last hour | Intraday scalping |
| 24 | Last day (default) | Daily trading review |
| 48 | Last 2 days | Weekly review |
| 168 | Last 7 days (max) | Full week analysis |

**Note**: The IB API may have limits on historical data availability. Orders older than the time window won't be displayed.

## Integration with Other Scripts

### Compatible Client IDs

| Script | Client ID | Purpose |
|--------|-----------|---------|
| account_monitor.py | 202-204 | Position monitoring |
| **Orders_monitor.py** | **205-207** | **Order monitoring** |
| Sanic3.9.py | Various | Order placement |
| TradeWatcher.py | 25 | Real-time order tracking |

All scripts can run simultaneously without client ID conflicts.

### Complementary Usage

**Real-Time Order Flow:**
```bash
# Terminal 1: Watch order execution in real-time
TradeWatcher.py

# Terminal 2: Monitor historical orders and fills
./Orders_monitor.py --account cash1

# Terminal 3: Monitor positions and P&L
./account_monitor.py --account cash1
```

## Troubleshooting

### Issue: "Connection refused"

**Solution:**
- Ensure IB Gateway or TWS is running
- Verify correct port (4001 for live, 4002 for paper)
- Check API settings in IB Gateway:
  - Configure → Settings → API → Settings
  - "Enable ActiveX and Socket Clients" checked
  - "Read-Only API" unchecked

### Issue: "No completed orders in last X hours"

**Possible Causes:**
1. No orders were placed/completed in the time window
2. IB API hasn't returned historical data yet (wait a few seconds)
3. Time window is too short (increase `--past-time`)
4. Orders lack log entries (fixed in v1.1)

**Solution:**
- Increase time window: `--past-time 48` or `--past-time 168`
- Verify orders exist in IB Gateway/TWS interface
- Enable debug logging to investigate: `--log orders_debug.log`
- Update to v1.1+ which handles orders without log entries

### Issue: Cancelled orders not appearing (Fixed in v1.1)

**Description:**
Cancelled unfilled orders visible in IBKR Portal were not appearing in the monitor, even though they were within the time window and correct account.

**Root Cause:**
- IB API's `reqCompletedOrdersAsync()` doesn't reliably return cancelled unfilled orders (0 fills)
- Orders retrieved after cancellation often have empty log entries, causing time filtering to skip them

**Fix Implemented (v1.1):**
1. **Event handlers** - Registered `orderStatusEvent` to capture real-time order status changes
2. **Cache-based fetching** - Uses `ib.trades()` cache which includes event-updated orders
3. **Log entry handling** - Orders without log entries are now included (assumed recent if in cache)

**Debug with logging:**
```bash
./Orders_monitor.py --account U22541307 --log logs/orders_debug.log
```

The log file will show:
- All trades in cache
- Order status and account matching
- Whether orders have log entries
- Why orders are included/excluded

### Issue: "Client ID already in use"

**Solution:**
- Another script is using the same client ID
- Check running scripts: `ps aux | grep python`
- Stop conflicting script or use different account profile

### Issue: Missing placement/completion times

**Possible Causes:**
- Order was placed before the current session
- Trade log is empty (rare)

**Behavior:**
- Times will show as "N/A"
- Order will still be displayed with other information

## Technical Details

### Architecture

- **Class**: `OrdersMonitor`
- **Pattern**: Async/await with ib_insync + event handlers
- **Update Cycle**: Fetch → Build → Format → Display
- **Error Handling**: Three levels (connection, loop, main)
- **Event Handling**: `orderStatusEvent` captures real-time status changes (v1.1+)

### Data Sources

1. **Open Orders**:
   - API: `reqAllOpenOrdersAsync()` - Populates cache
   - Data: `ib.trades()` cache - Includes event-updated orders (v1.1+)

2. **Completed Orders**:
   - API: `reqCompletedOrdersAsync(apiOnly=False)` - Populates cache
   - Data: `ib.trades()` cache - Includes cancelled orders without log entries (v1.1+)

3. **Executions**:
   - Data: `ib.fills()` - Session fills cache

### Time Filtering

- **Server-Side**: None (IB API limitation)
- **Client-Side**: Python filtering by log timestamps
- **Placement Time**: First log entry with "Submit" status
- **Completion Time**: Last log entry
- **No Log Entries**: Orders without timestamps are included (assumed recent if in cache, v1.1+)

### Performance

- **API Calls**: 2 async calls per cycle (open + completed orders)
- **Memory**: Minimal (only displays filtered data)
- **CPU**: Low (pandas DataFrame operations)
- **Network**: ~50 KB/cycle (typical)

## Examples

### Monitor Today's Trading Activity

```bash
# See all orders from today (24 hours)
./Orders_monitor.py --account U18283054 --past-time 24
```

### Review Weekend Trading

```bash
# Friday close to Monday open (72 hours)
./Orders_monitor.py --account U18283054 --past-time 72
```

### Quick Refresh for Active Trading

```bash
# Update every second during active trading
./Orders_monitor.py --account U22541307 --interval 1 --past-time 1
```

### Full Week Analysis

```bash
# See entire week of trading (168 hours = 7 days)
./Orders_monitor.py --account U18283054 --past-time 168
```

## Debug Logging

The `--log` option enables comprehensive debug logging to troubleshoot order visibility issues.

### Enable Logging

```bash
# Create logs directory if needed
mkdir -p logs

# Run with logging enabled
./Orders_monitor.py --account U22541307 --log logs/orders_debug.log
```

### What Gets Logged

The debug log captures:

1. **Connection Details**
   - Account number, port, client ID
   - History window configuration

2. **Order Cache Analysis**
   - Total trades in cache
   - Each order's ID, symbol, status, and account
   - OrderStatus.DoneStates values

3. **Filtering Decisions**
   - Why each order is included or excluded
   - Account matching results
   - Time window comparisons
   - Log entry availability

4. **Event Handler Activity**
   - Order status change events
   - Real-time order updates

### Example Log Output

```
2025-12-04 10:43:35 - INFO - fetch_completed_orders() called
2025-12-04 10:43:35 - INFO - Cutoff time: 2025-12-03 15:43:35+00:00
2025-12-04 10:43:35 - INFO - Total trades in cache: 2
2025-12-04 10:43:35 - INFO -   - Order 0: KALA Status=Cancelled Account=U22541307
2025-12-04 10:43:35 - INFO -   - Order 0: SBEV Status=Cancelled Account=U22541307
2025-12-04 10:43:35 - INFO - OrderStatus.DoneStates = {'Cancelled', 'Filled', 'ApiCancelled'}
2025-12-04 10:43:35 - INFO - Analyzing all trades:
2025-12-04 10:43:35 - INFO -   - Order 0: KALA
2025-12-04 10:43:35 - INFO -     Status: Cancelled | Account: U22541307
2025-12-04 10:43:35 - INFO -     Last log time: None
2025-12-04 10:43:35 - INFO -     In DoneStates? True
2025-12-04 10:43:35 - INFO -     Matches account? True
2025-12-04 10:43:35 - INFO - Including order 0: no log entries (assuming recent)
```

### Troubleshooting with Logs

**Orders not appearing?** Check the log for:
- ✅ Is the order in the cache? Look for `Total trades in cache`
- ✅ Does the status match? Check `Status:` and `In DoneStates?`
- ✅ Does the account match? Check `Matches account?`
- ✅ Is it within the time window? Check `Last log time` vs `Cutoff time`
- ✅ Was it included or skipped? Look for `Including` or `Skipping` messages

**Note:** Logs write to file only, not console, keeping the display clean.

## Differences from TradeWatcher.py

| Feature | Orders_monitor.py | TradeWatcher.py |
|---------|-------------------|-----------------|
| **Purpose** | Historical review | Real-time monitoring |
| **Open Orders** | ✅ Displays | ✅ Displays |
| **Completed Orders** | ✅ With times | ❌ Not shown |
| **Executions** | ✅ With P&L | ✅ With P&L |
| **Time Window** | Configurable (1-168h) | Session only |
| **Update Method** | Polling | Event-driven |
| **Best For** | Review & analysis | Live trading |

## Limitations

1. **Historical Data**: Limited by IB API availability (typically recent orders only)
2. **Cross-Session**: Orders from previous sessions may not appear
3. **Time Accuracy**: Depends on IB Gateway clock synchronization
4. **Refresh Latency**: 3-second default means ~3s lag for order updates
5. **Memory**: Long time windows with many orders may use more memory

## Future Enhancements

Potential improvements for future versions:

- [ ] Export to CSV/JSON for analysis
- [ ] Filter by symbol
- [ ] Filter by order status
- [ ] P&L summary by day/week
- [ ] Color-coded output (green/red for P&L)
- [ ] Web dashboard with real-time updates
- [ ] Order statistics (fill rate, avg time to fill)
- [ ] Alert on order fills/cancellations

## Support

For issues or questions:
1. Check this README
2. Review `/home/tom/Documents/ibkr_scripts/monitors/CLAUDE.md` for technical details
3. Verify IB Gateway connection and settings
4. Check script logs for error messages

## Version History

### v1.1 (December 4, 2025) - Cancelled Orders Fix

**Major Bug Fix:**
- ✅ **Fixed cancelled orders not appearing** - Orders now display even when lacking log entries
- ✅ **Event handler implementation** - Registered `orderStatusEvent` to capture real-time status changes
- ✅ **Cache-based fetching** - Uses `ib.trades()` cache for complete order visibility

**New Features:**
- ✅ **Debug logging** - Added `--log` option for file-based troubleshooting
- ✅ **Direct account input** - Changed `--account` to accept account numbers directly (e.g., U22541307)
- ✅ **Port selection** - Added `--port` parameter (default 4001 for live, 4002 for paper)
- ✅ **Client ID control** - Added `--client-id` parameter (default 206)

**Improvements:**
- ✅ **Clean console output** - Debug logs only write to file, not console
- ✅ **Comprehensive logging** - Shows all cache trades, filtering decisions, and time comparisons
- ✅ **Better time handling** - Orders without timestamps are included if in cache

**Technical Changes:**
- Event handler registration in `connect_ib()` method (line 102)
- Added `on_order_status()` event handler method
- Modified `fetch_open_orders()` to use cache (lines 153-187)
- Modified `fetch_completed_orders()` to use cache and handle missing logs (lines 189-253)
- Updated argument parser to support new options
- Removed `StreamHandler` from logging (file-only output)

**Files Modified:**
- `/home/tom/Documents/ibkr_scripts/monitors/Orders_monitor.py`

**Breaking Changes:**
- `--account` now requires account number (U22541307) instead of profile name (margin)
- For compatibility, use `--port 4001` (live) or `--port 4002` (paper)

### v1.0 (December 3, 2025)
- Initial release
- Three-table display (open, completed, executions)
- Configurable time window (1-168 hours)
- Multi-account profile support (cash1, margin, paper)
- Placement and completion timestamps
- Row count summaries
- Validation for all parameters

---

**Script Location**: `/home/tom/Documents/ibkr_scripts/monitors/Orders_monitor.py`
**Launcher Script**: `/home/tom/Documents/ibkr_scripts/monitors/run_orders_monitor.sh`
**Documentation**: `/home/tom/Documents/ibkr_scripts/monitors/ORDERS_MONITOR_README.md`
