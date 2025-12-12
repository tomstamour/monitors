# IB Gateway Client Connection Monitor

## Overview

`IBG_clients_monitor.py` is a real-time monitoring tool that displays all client connections to IB Gateway/TWS. It shows Client ID, process details, script names, ports, and connection status in a formatted table that updates every 30 seconds.

## Features

- **Real-time Connection Monitoring**: Tracks all active connections to IB Gateway
- **Smart Client ID Detection**: Automatically extracts Client IDs from script configurations
- **Process Details**: Shows PID, script name, port, and local port for each connection
- **Multi-Port Support**: Monitors Live (4001), Paper (4002), and TWS ports (7496, 7497)
- **Clean Table Format**: Professional ASCII table output with `tabulate`
- **No IB API Required**: Uses system-level tools (`lsof`, `ps`) for monitoring
- **Auto-Updates**: Refreshes every 30 seconds (configurable)

## Installation

### Prerequisites

1. **Python 3.7+** (for asyncio.run support)
2. **lsof** command-line tool
3. **Python packages**: pandas, tabulate

### Install Dependencies

```bash
# Install required Python packages
pip3 install --user --break-system-packages pandas tabulate

# Install lsof (if not already installed)
sudo apt install lsof
```

## Usage

### Quick Start

```bash
cd /home/tom/Documents/ibkr_scripts/monitors
./run_clients_monitor.sh
```

### Manual Start

```bash
python3 IBG_clients_monitor.py
```

### Stop the Monitor

Press `Ctrl+C` to stop the monitor gracefully.

## Configuration

Edit the configuration section in `IBG_clients_monitor.py`:

```python
# ===================================
# CONFIGURATION
# ===================================
IB_GATEWAY_PORTS = [4001, 4002, 7496, 7497]  # Ports to monitor
REFRESH_INTERVAL = 30  # Seconds between updates
```

### Port Reference

| Port | Service | Account Type |
|------|---------|--------------|
| 4001 | IB Gateway | Live Trading |
| 4002 | IB Gateway | Paper Trading |
| 7496 | TWS | Live Trading |
| 7497 | TWS | Paper Trading |

## Output Example

```
========================================================================================================================
IB GATEWAY CLIENT CONNECTIONS - 2025-10-24 13:45:35
========================================================================================================================
+-------------+-------+-------------------------+--------------+--------------+-------------+
|   Client ID |   PID | Script Name             | Port         |   Local Port | Status      |
|-------------+-------+-------------------------+--------------+--------------+-------------|
|           1 | 42233 | Sanic3.9.py (Test_v3.9) | 4002 (Paper) |        37616 | ESTABLISHED |
|         201 | 70912 | position_monitor.py     | 4002 (Paper) |        36704 | ESTABLISHED |
+-------------+-------+-------------------------+--------------+--------------+-------------+
------------------------------------------------------------------------------------------------------------------------
Total Connections: 2
========================================================================================================================
```

### Column Descriptions

- **Client ID**: IB API Client ID (extracted from script configs)
- **PID**: Process ID of the connected client
- **Script Name**: Name of the Python script (with config info for Sanic)
- **Port**: IB Gateway port (with Live/Paper indicator)
- **Local Port**: Client-side local port number
- **Status**: Connection status (ESTABLISHED)

## How It Works

### Client ID Detection

The monitor automatically extracts Client IDs from:

1. **Sanic scripts**: Reads `IB_CLIENT_ID` from config files (e.g., `ConfigSanic_Test_v3.9.txt`)
2. **Python scripts**: Reads `CLIENT_ID` constant from script source (e.g., `position_monitor.py`)
3. **Fallback**: Shows "Unknown" if Client ID cannot be determined

### System Architecture

```
┌─────────────────────────────────────────────────────────┐
│  1. Connection Detection (lsof)                         │
│     - Scan ports: 4001, 4002, 7496, 7497               │
│     - Filter: ESTABLISHED connections only              │
│     - Exclude: IB Gateway process itself (java)         │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  2. Process Information (/proc)                         │
│     - Read /proc/{pid}/cmdline for command              │
│     - Read /proc/{pid}/cwd for working directory        │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  3. Client ID Extraction                                │
│     - Parse config files (Sanic scripts)                │
│     - Parse Python source (other scripts)               │
│     - Extract CLIENT_ID / IB_CLIENT_ID                  │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  4. Table Display (tabulate)                            │
│     - Format data as DataFrame                          │
│     - Render ASCII table                                │
│     - Update every 30 seconds                           │
└─────────────────────────────────────────────────────────┘
```

## Troubleshooting

### No Connections Found

**Possible Causes:**
- IB Gateway is not running
- No clients are currently connected
- `lsof` command failed or requires elevated privileges

**Solutions:**
```bash
# Check if IB Gateway is running
ps aux | grep java | grep -i gateway

# Check if lsof is installed
which lsof

# Test lsof manually
lsof -i :4001,4002
```

### Client ID Shows "Unknown"

**Possible Causes:**
- Script doesn't use standard CLIENT_ID variable name
- Config file not in expected location
- Permission denied reading config/script files

**Solutions:**
- Ensure Sanic configs use `IB_CLIENT_ID=X` format
- Ensure Python scripts use `CLIENT_ID = X` format
- Check file permissions for config files

### Script Name Incorrect

**Possible Causes:**
- Unusual script naming convention
- Script launched from different directory

**Solution:**
- The script name is extracted via regex from cmdline
- For custom scripts, update the `get_script_name()` method

## Integration with Other Scripts

### Client ID Coordination

This monitor helps you track Client IDs across your trading ecosystem:

```
Client ID Range Guide:
1-99:     Trading strategy bots (Sanic, UTbot)
100-199:  Webhook servers and order executors
200-299:  Monitoring scripts (position_monitor, trade watchers)
900-999:  Testing and development
```

### Running Alongside Other Monitors

You can run multiple monitors simultaneously:

```bash
# Terminal 1: Position monitor
cd /home/tom/Documents/ibkr_scripts/monitors
./run_monitor.sh

# Terminal 2: Client connection monitor
cd /home/tom/Documents/ibkr_scripts/monitors
./run_clients_monitor.sh

# Terminal 3: Trade watcher
cd /home/tom/Documents/ibkr_scripts/03_IBgateway_scripts
python3 TradeWatcher.py
```

## Files

```
monitors/
├── IBG_clients_monitor.py       # Main monitoring script (370 lines)
├── run_clients_monitor.sh       # Launcher with dependency checks
├── README_clients_monitor.md    # This documentation
├── position_monitor.py          # Position/P&L monitor
└── run_monitor.sh               # Position monitor launcher
```

## Technical Details

### Dependencies

- **subprocess**: Execute `lsof` and parse output
- **asyncio**: Async/await pattern for monitoring loop
- **pandas**: DataFrame for data organization
- **tabulate**: ASCII table formatting
- **re**: Regex for parsing cmdlines and config files

### Performance

- **Memory**: < 50 MB (Python + dependencies)
- **CPU**: Negligible (only active during 1-2s update cycle every 30s)
- **Disk I/O**: Minimal (reads /proc and config files once per cycle)
- **Network**: None (system-level monitoring only)

### Limitations

- Only works for current user's processes (no root required)
- Relies on standard naming conventions for Client ID extraction
- Cannot detect Client IDs from compiled binaries or obfuscated code
- Updates every 30 seconds (not real-time instant detection)

## Future Enhancements

Potential improvements:

1. **Connection History**: Log connections/disconnections to CSV/DB
2. **Alerts**: Notify when unexpected Client ID connects
3. **Web Dashboard**: Real-time browser-based view
4. **Client ID Conflicts**: Detect duplicate Client IDs
5. **Connection Duration**: Track uptime for each connection
6. **Bandwidth Monitoring**: Track network usage per client

## Support

For issues or questions:
- Check logs for error messages
- Verify `lsof` is installed and working
- Ensure Python 3.7+ is being used
- Review CLAUDE.md for technical architecture details

---

**Created**: October 24, 2025
**Version**: 1.0
**Author**: Claude (Anthropic)
**Project**: IBKR Trading Scripts Suite
