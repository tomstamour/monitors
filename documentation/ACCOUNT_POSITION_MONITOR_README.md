# IB Gateway Position Monitor

A real-time monitoring script that displays your IBKR account positions, market values, P&L, cash balance, and total account value in a formatted table. Updates every 30 seconds.

## Features

- **Real-time position monitoring** with current market prices
- **Detailed P&L tracking** (both dollars and percentage)
- **Account summary** with cash balance and total market value
- **Auto-refresh** every 30 seconds (configurable)
- **Clean table format** using `tabulate` library
- **Graceful error handling** with reconnection support

## Requirements

```bash
pip install ib_insync pandas tabulate
```

## Configuration

Edit the configuration section at the top of `position_monitor.py`:

```python
# Required Configuration
ACCOUNT_NUMBER = "DU123456"       # Your IBKR account number
                                  # Paper trading: starts with "DU"
                                  # Live trading: starts with "U"

# Connection Settings
IB_GATEWAY_HOST = "127.0.0.1"     # IB Gateway host
IB_GATEWAY_PORT = 4002            # 4002 for Paper, 4001 for Live
CLIENT_ID = 26                    # Unique client ID (avoid conflicts)

# Update Settings
REFRESH_INTERVAL = 30             # Seconds between updates
```

## Usage

### 1. Start IB Gateway

Ensure IB Gateway is running and configured:
- **Paper Trading**: Port 4002
- **Live Trading**: Port 4001
- API settings enabled (Configure → Settings → API → Settings)
- "Enable ActiveX and Socket Clients" checked
- "Read-Only API" unchecked (for position access)

### 2. Update Account Number

Edit `position_monitor.py` and set your account number:

```python
ACCOUNT_NUMBER = "DU123456"  # Replace with your actual account
```

### 3. Run the Script

```bash
cd /home/tom/Documents/ibkr_scripts/monitors
python position_monitor.py
```

Or make it executable:

```bash
chmod +x position_monitor.py
./position_monitor.py
```

### 4. Stop the Script

Press `Ctrl+C` to gracefully stop the monitor.

## Sample Output

```
====================================================================================================
ACCOUNT POSITIONS - 2025-10-24 11:49:32 (Account: DU123456)
====================================================================================================
+---------+-----------+-----------+----------------+---------------+-----------+----------+
| Symbol  | Quantity  | Avg Cost  | Current Price  | Market Value  | P&L ($)   | P&L (%)  |
+---------+-----------+-----------+----------------+---------------+-----------+----------+
| TSLA    | 100       | $250.50   | $265.75        | $26,575.00    | +$1,525.00| +6.09%   |
| NVDA    | 50        | $450.00   | $448.25        | $22,412.50    | -$87.50   | -0.39%   |
+---------+-----------+-----------+----------------+---------------+-----------+----------+
----------------------------------------------------------------------------------------------------
Cash (USD):              $15,432.75
----------------------------------------------------------------------------------------------------
TOTAL MARKET VALUE:      $64,420.25
====================================================================================================
```

## Table Columns Explained

- **Symbol**: Stock ticker symbol
- **Quantity**: Number of shares held (positive = long, negative = short)
- **Avg Cost**: Average cost per share (entry price)
- **Current Price**: Current market price (real-time from IB)
- **Market Value**: Total value of position (Quantity × Current Price)
- **P&L ($)**: Unrealized profit/loss in dollars
- **P&L (%)**: Unrealized profit/loss as percentage of cost basis
- **Cash**: Available cash in USD
- **Total Market Value**: Net Liquidation Value (all positions + cash)

## Troubleshooting

### Connection Issues

**Error: Connection refused**
- Ensure IB Gateway/TWS is running
- Check that API is enabled in IB Gateway settings
- Verify the port number (4002 for paper, 4001 for live)

**Error: Connection timeout**
- Check firewall settings
- Ensure IB Gateway is not blocking connections
- Try restarting IB Gateway

### No Positions Displayed

- Verify `ACCOUNT_NUMBER` is correct
- Check that you have positions in the account
- Ensure "Read-Only API" is unchecked in IB Gateway settings

### Market Prices Not Updating

- Ensure you have active market data subscriptions in your IBKR account
- Check that the markets are open (or you have extended hours data)
- Verify the symbol is valid and trading

## Advanced Configuration

### Change Update Frequency

```python
REFRESH_INTERVAL = 10  # Update every 10 seconds
```

### Switch to Live Trading

```python
IB_GATEWAY_PORT = 4001          # Live trading port
ACCOUNT_NUMBER = "U123456"      # Live account number
```

### Enable Debug Logging

```python
LOG_LEVEL = logging.INFO  # Show detailed connection logs
```

### Change Client ID

If you get "Client ID already in use" errors:

```python
CLIENT_ID = 27  # Choose a different number (1-999)
```

## Integration with Other Scripts

This monitor uses Client ID 26 by default. If you're running other IB scripts simultaneously:

- Ensure each script uses a **unique** `CLIENT_ID`
- Your existing scripts use various IDs (1, 8, 25, etc.)
- Client ID 26 is chosen to avoid conflicts

## Files

- `position_monitor.py` - Main monitoring script
- `README.md` - This documentation file

## Notes

- The script appends output (doesn't clear screen) so you can review historical updates
- Market data subscriptions are requested and canceled for each update cycle
- Unrealized P&L is calculated based on current market price vs. average cost
- Cash and Total Market Value are fetched from IBKR account summary

## Support

For issues or questions:
1. Check IB Gateway connection and settings
2. Verify account number and permissions
3. Review IB API documentation: https://interactivebrokers.github.io/tws-api/
4. Check `ib_insync` documentation: https://ib-insync.readthedocs.io/
