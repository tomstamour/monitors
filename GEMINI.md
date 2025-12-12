# IBKR Monitoring Scripts

This project consists of a collection of Python scripts designed to monitor an Interactive Brokers (IBKR) account. The scripts are intended to be run from the command line and provide real-time insights into account status, positions, and orders.

## Project Overview

The primary purpose of these scripts is to provide detailed, real-time monitoring of an IBKR account. They connect to the IB Gateway and use the `ib_insync` library to fetch and display data. The project includes monitors for account positions, detailed order history, and a utility for monitoring client connections to the IB Gateway.

## Scripts

### `account_monitor.py`

This script provides a high-level overview of the account, including:
*   Current positions and their P&L
*   Account cash balance
*   Total market value
*   A summary of open orders

**How to run:**
```bash
# Monitor the 'cash1' account profile
./account_monitor.py --account cash1

# Monitor the 'paper' account profile with a 5-second refresh interval
./account_monitor.py --account paper --interval 5
```

### `Orders_monitor.py`

This script offers a more detailed view of orders and executions:
*   A table of open orders
*   A table of completed (filled or cancelled) orders within a configurable time window
*   A table of individual trade executions (fills) with commission data

**How to run:**
```bash
# Monitor the 'cash1' account with the default 24-hour history
./Orders_monitor.py --account cash1

# Monitor the 'margin' account with a 48-hour history
./Orders_monitor.py --account margin --past-time 48

# Log output to a file
./Orders_monitor.py --account U22541307 --log ./logs/Orders_monitor.log
```

### `IBG_clients_monitor.py`

This is a utility script that does not connect to IBKR directly. Instead, it inspects the system to see which other scripts are currently connected to the IB Gateway. It provides a table of:
*   Client ID
*   Process ID (PID)
*   The command used to run the script
*   The port being used for the connection

**How to run:**
```bash
./IBG_clients_monitor.py
```

## Dependencies

The scripts rely on the following Python libraries:
*   `ib_insync`
*   `pandas`
*   `tabulate`

These are not specified in a `requirements.txt` file and must be installed manually.

## Configuration

The `account_monitor.py` and `Orders_monitor.py` scripts use a system of account profiles defined within the scripts themselves. These profiles (`cash1`, `margin`, `paper`) contain the account number, connection port, and a unique client ID. The desired profile is selected at runtime using the `--account` command-line argument.

## Development Conventions

*   The scripts are written in Python and make extensive use of the `asyncio` library for asynchronous operations.
*   A class-based structure is used to encapsulate the monitoring logic (e.g., `PositionMonitor`, `OrdersMonitor`).
*   Command-line arguments are parsed using Python's `argparse` library.
*   Data is structured using `pandas` DataFrames and displayed in the console using the `tabulate` library for clear, readable tables.
*   The scripts are well-documented with docstrings and comments.
