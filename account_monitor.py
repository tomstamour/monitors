#!/usr/bin/env python3
"""
IB Gateway Account Monitor
Displays account positions, cash, and total market value in a formatted table.
Updates every 3 seconds by default.

Usage:
    ./account_monitor.py --account cash1    # Live account U18283054
    ./account_monitor.py --account margin   # Live account U22541307
    ./account_monitor.py --account paper    # Paper account DUK106239
    ./account_monitor.py --account cash1 --interval 5  # Custom refresh interval
"""

import asyncio
import argparse
import sys
import pandas as pd
from ib_insync import IB
import time
from tabulate import tabulate
import logging

# ===================================
# ACCOUNT CONFIGURATIONS
# ===================================
ACCOUNT_CONFIGS = {
    'cash1': {
        'account_number': 'U18283054',
        'port': 4001,
        'client_id': 202,
        'description': 'Live Cash Account 1'
    },
    'margin': {
        'account_number': 'U22541307',
        'port': 4001,
        'client_id': 203,
        'description': 'Live Margin Account'
    },
    'paper': {
        'account_number': 'DUK106239',
        'port': 4002,
        'client_id': 204,
        'description': 'Paper Trading Account'
    }
}

# Connection defaults
IB_GATEWAY_HOST = "127.0.0.1"
DEFAULT_REFRESH_INTERVAL = 3  # Seconds
LOG_LEVEL = logging.WARNING

# ===================================
# END CONFIGURATION
# ===================================


class PositionMonitor:
    """Monitor IBKR account positions and display in a formatted table."""

    def __init__(self, account_number, host, port, client_id, refresh_interval, log_level=logging.WARNING):
        """
        Initialize the position monitor.

        Args:
            account_number: IBKR account number
            host: IB Gateway host address
            port: IB Gateway port
            client_id: Unique client ID for connection
            refresh_interval: Seconds between updates
            log_level: Logging level
        """
        self.ib = IB()
        self.account = account_number
        self.host = host
        self.port = port
        self.client_id = client_id
        self.refresh_interval = refresh_interval

        # Setup logging
        if log_level == logging.INFO:
            from ib_insync import util
            util.logToConsole(log_level)

    async def connect_ib(self):
        """Connect to IB Gateway/TWS."""
        try:
            print(f"Connecting to IB Gateway at {self.host}:{self.port} with ClientID {self.client_id}...")
            await self.ib.connectAsync(self.host, self.port, clientId=self.client_id, timeout=15)
            await asyncio.sleep(0.1)

            if self.ib.isConnected():
                print(f"✓ Successfully connected to IB Gateway")
                print(f"✓ Monitoring account: {self.account}")

                # Request all open orders to ensure they're populated
                print(f"✓ Requesting open orders...")
                await self.ib.reqAllOpenOrdersAsync()
                await asyncio.sleep(0.5)  # Allow time for orders to populate

                print()
                return True
            else:
                print("✗ Connection failed: isConnected() returned False")
                return False

        except asyncio.TimeoutError:
            print(f"✗ Connection timed out after 15 seconds")
            return False
        except ConnectionRefusedError:
            print(f"✗ Connection refused. Ensure IB Gateway/TWS is running on {self.host}:{self.port}")
            return False
        except Exception as e:
            print(f"✗ Connection error: {e}")
            import traceback
            traceback.print_exc()
            return False

    async def fetch_positions_data(self):
        """Fetch positions and account data from IB."""
        if not self.ib.isConnected():
            return None, None, None

        # Request positions and account summary
        positions = self.ib.positions(account=self.account)
        account_values = self.ib.accountValues(account=self.account)

        # Request market data for each position to get current prices
        # Store ticker objects in a dictionary keyed by contract
        tickers = {}
        for pos in positions:
            if not pos.contract.conId:
                # Qualify the contract if not already qualified
                await self.ib.qualifyContractsAsync(pos.contract)

            # Skip market data requests for OTC/PINK stocks - API doesn't support them well
            # We'll use the position's marketValue instead
            if pos.contract.exchange in ['PINK', 'OTC', 'OTCBB']:
                # Don't request market data for OTC stocks
                continue
            else:
                # Request real-time streaming data for regular stocks
                ticker = self.ib.reqMktData(pos.contract, '', False, False)
                tickers[pos.contract.conId] = ticker

        # Allow time for market data to arrive
        await asyncio.sleep(1.5)

        # Cancel market data subscriptions to avoid accumulating subscriptions
        for pos in positions:
            # Skip OTC stocks (we didn't subscribe to them)
            if pos.contract.exchange not in ['PINK', 'OTC', 'OTCBB']:
                self.ib.cancelMktData(pos.contract)

        return positions, account_values, tickers

    async def fetch_open_orders(self):
        """Fetch open orders from IB."""
        if not self.ib.isConnected():
            return []

        # Import DoneStates constant for reliable status filtering
        from ib_insync import OrderStatus

        # Actively request fresh order data from IB Gateway
        # This returns fresh trades directly from the API, not cached data
        trades = await self.ib.reqAllOpenOrdersAsync()

        # Filter by account and exclude done states
        # OrderStatus.DoneStates includes: Filled, Cancelled, Inactive, ApiCancelled, PendingCancel
        account_trades = [
            t for t in trades
            if t.order.account == self.account
            and t.orderStatus.status not in OrderStatus.DoneStates
        ]

        return account_trades

    def build_orders_table(self, open_trades):
        """Build formatted table from open orders data."""

        orders_data = []

        for trade in open_trades:
            order = trade.order
            contract = trade.contract
            status = trade.orderStatus

            # Determine price to display based on order type
            if order.orderType == 'MKT':
                price_display = 'MKT'
            elif order.orderType in ['PEG MID', 'PEGMID']:
                price_display = 'PEG'
            elif order.orderType in ['STP', 'STP LMT']:
                # For stop orders, show stop price (auxPrice)
                if order.auxPrice and order.auxPrice != float('inf'):
                    price_display = order.auxPrice
                else:
                    price_display = 'N/A'
            else:
                # For limit orders, show limit price
                if order.lmtPrice and order.lmtPrice != float('inf'):
                    price_display = order.lmtPrice
                else:
                    price_display = 'N/A'

            # Get status information
            order_status = status.status if status else 'Unknown'
            filled_qty = status.filled if status else 0
            remaining_qty = status.remaining if status else order.totalQuantity

            orders_data.append({
                'Order ID': order.orderId,
                'Symbol': contract.symbol,
                'Action': order.action,
                'Quantity': round(order.totalQuantity),
                'Order Type': order.orderType,
                'Price': price_display,
                'Filled': round(filled_qty),
                'Remaining': round(remaining_qty),
                'Status': order_status
            })

        # Create DataFrame
        if orders_data:
            df = pd.DataFrame(orders_data)
        else:
            # Empty DataFrame with columns
            df = pd.DataFrame(columns=['Order ID', 'Symbol', 'Action', 'Quantity', 'Order Type', 'Price', 'Filled', 'Remaining', 'Status'])

        return df

    def build_positions_table(self, positions, account_values, tickers):
        """Build formatted table from positions and account data."""

        # Extract cash and total net liquidation value from account values
        # Multi-currency support: Check BASE, CAD, USD in priority order
        settled_cash_cad = 0.0
        net_liquidation_cad = 0.0
        net_liquidation_usd = 0.0
        base_currency = None

        for av in account_values:
            # Get settled cash (CAD preferred, then BASE, then USD)
            if av.tag == 'SettledCash':
                if av.currency == 'CAD':
                    settled_cash_cad = float(av.value)
                elif av.currency == 'BASE' and settled_cash_cad == 0.0:
                    settled_cash_cad = float(av.value)

            # Get total net liquidation value (CAD for total, USD for positions)
            elif av.tag == 'NetLiquidation':
                if av.currency == 'CAD':
                    net_liquidation_cad = float(av.value)
                elif av.currency == 'BASE' and net_liquidation_cad == 0.0:
                    net_liquidation_cad = float(av.value)

            # Get NetLiquidationByCurrency for USD positions value
            elif av.tag == 'NetLiquidationByCurrency' and av.currency == 'USD':
                net_liquidation_usd = float(av.value)

            # Try to detect base currency
            elif av.tag == 'TotalCashValue' and av.currency in ['CAD', 'USD', 'EUR', 'GBP']:
                if base_currency is None and float(av.value) > 0:
                    base_currency = av.currency

        # Build positions data
        positions_data = []

        for pos in positions:
            symbol = pos.contract.symbol
            quantity = pos.position
            avg_cost = pos.avgCost

            # Get market price from ticker object
            market_price = avg_cost  # Default fallback

            # Try to get price from ticker if available
            ticker = tickers.get(pos.contract.conId)
            if ticker:
                # Try multiple price sources in order of preference
                if ticker.marketPrice() and ticker.marketPrice() > 0:
                    market_price = ticker.marketPrice()
                elif ticker.last and ticker.last > 0:
                    market_price = ticker.last
                elif ticker.close and ticker.close > 0:
                    market_price = ticker.close
                elif ticker.bid and ticker.ask and ticker.bid > 0 and ticker.ask > 0:
                    # Use mid-point of bid/ask for OTC stocks
                    market_price = (ticker.bid + ticker.ask) / 2
                elif ticker.bid and ticker.bid > 0:
                    market_price = ticker.bid
                elif ticker.ask and ticker.ask > 0:
                    market_price = ticker.ask

            # If still no price, try getting it from the position's market value
            if market_price == avg_cost and hasattr(pos, 'marketValue') and pos.marketValue and quantity != 0:
                calculated_price = abs(pos.marketValue / quantity)
                if calculated_price > 0:
                    market_price = calculated_price

            # Calculate market value
            market_value = quantity * market_price

            # Calculate P&L
            cost_basis = quantity * avg_cost
            pnl_dollars = market_value - cost_basis
            pnl_percent = (pnl_dollars / abs(cost_basis) * 100) if cost_basis != 0 else 0

            positions_data.append({
                'Symbol': symbol,
                'Quantity': round(quantity),
                'Avg Cost': avg_cost,
                'Current Price': market_price,
                'Market Value': market_value,
                'P&L ($)': pnl_dollars,
                'P&L (%)': pnl_percent
            })

        # Create DataFrame
        if positions_data:
            df = pd.DataFrame(positions_data)
        else:
            # Empty DataFrame with columns
            df = pd.DataFrame(columns=['Symbol', 'Quantity', 'Avg Cost', 'Current Price', 'Market Value', 'P&L ($)', 'P&L (%)'])

        # Return DataFrame and multi-currency values
        return df, settled_cash_cad, net_liquidation_cad, net_liquidation_usd, base_currency

    def format_orders_output(self, df):
        """Format the orders table for display."""

        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')

        # Start building output
        output = []
        output.append("=" * 120)
        output.append(f"OPEN ORDERS - {timestamp} (Account: {self.account})")
        output.append("=" * 120)

        if not df.empty:
            # Format the DataFrame for display
            df_display = df.copy()

            # Format price column (handle both numeric and string values)
            def format_price(price):
                if isinstance(price, (int, float)):
                    return f"${price:,.2f}"
                else:
                    return price  # Return as-is for 'MKT', 'PEG', 'N/A'

            df_display['Price'] = df_display['Price'].apply(format_price)

            # Create table using tabulate
            table = tabulate(df_display, headers='keys', tablefmt='psql', showindex=False)
            output.append(table)
        else:
            output.append("No open orders.")

        output.append("=" * 120)
        output.append("")  # Empty line for separation

        return "\n".join(output)

    def format_table_output(self, df, settled_cash_cad, net_liquidation_cad, net_liquidation_usd, base_currency):
        """Format the table for display with multi-currency support."""

        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
        currency_label = base_currency if base_currency else 'CAD'

        # Start building output
        output = []
        output.append("=" * 100)
        output.append(f"ACCOUNT POSITIONS - {timestamp} (Account: {self.account})")
        output.append("=" * 100)

        if not df.empty:
            # Format the DataFrame for display
            df_display = df.copy()

            # Format numeric columns
            df_display['Avg Cost'] = df_display['Avg Cost'].apply(lambda x: f"${x:,.2f}")
            df_display['Current Price'] = df_display['Current Price'].apply(lambda x: f"${x:,.2f}")
            df_display['Market Value'] = df_display['Market Value'].apply(lambda x: f"${x:,.2f}")
            df_display['P&L ($)'] = df_display['P&L ($)'].apply(lambda x: f"${x:+,.2f}")
            df_display['P&L (%)'] = df_display['P&L (%)'].apply(lambda x: f"{x:+.2f}%")

            # Create table using tabulate
            table = tabulate(df_display, headers='keys', tablefmt='psql', showindex=False)
            output.append(table)
        else:
            output.append("No positions found.")

        # Multi-currency footer with CAD values as requested
        output.append("-" * 100)
        output.append(f"CASH ({currency_label}):              ${settled_cash_cad:,.2f}")
        output.append("-" * 100)
        output.append(f"TOTAL VALUE ({currency_label}):      ${net_liquidation_cad:,.2f}")

        # Show USD positions value if available
        if net_liquidation_usd > 0:
            output.append("-" * 100)
            output.append(f"USD Positions Value:     ${net_liquidation_usd:,.2f}")

        output.append("=" * 100)
        output.append("")  # Empty line for separation

        return "\n".join(output)

    async def monitor_loop(self):
        """Main monitoring loop - updates every refresh_interval seconds."""

        while self.ib.isConnected():
            try:
                # Fetch both open orders and positions data concurrently
                # This eliminates the 1.5s gap between displaying the two tables
                open_trades, positions_data = await asyncio.gather(
                    self.fetch_open_orders(),
                    self.fetch_positions_data()
                )

                # Unpack positions data
                positions, account_values, tickers = positions_data

                # Build both tables
                orders_df = self.build_orders_table(open_trades)

                if positions is not None and account_values is not None:
                    df, settled_cash_cad, net_liquidation_cad, net_liquidation_usd, base_currency = \
                        self.build_positions_table(positions, account_values, tickers)
                else:
                    df = None

                # Format both outputs
                orders_output = self.format_orders_output(orders_df)

                if df is not None:
                    positions_output = self.format_table_output(df, settled_cash_cad, net_liquidation_cad,
                                                               net_liquidation_usd, base_currency)
                else:
                    positions_output = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Warning: No data received from IB"

                # Print both tables together (synchronized display)
                print(orders_output)
                print(positions_output)

                # Wait before next update
                await asyncio.sleep(self.refresh_interval)

            except Exception as e:
                print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Error in monitor loop: {e}")
                import traceback
                traceback.print_exc()
                await asyncio.sleep(self.refresh_interval)

        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Monitor loop exited: IB connection lost")

    async def run(self):
        """Main run method."""

        # Connect to IB
        if await self.connect_ib():
            print("Starting position monitor...\n")

            # Run monitoring loop
            await self.monitor_loop()
        else:
            print("Could not connect to IB Gateway. Exiting.")

        # Cleanup
        if self.ib.isConnected():
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Disconnecting from IB...")
            self.ib.disconnect()

        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Position monitor stopped.")


def parse_arguments():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description='IB Gateway Account Position Monitor',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Available Accounts:
  cash1     - Live Cash Account 1 (U18283054) - Port 4001 - ClientID 202
  margin    - Live Margin Account (U22541307) - Port 4001 - ClientID 203
  paper     - Paper Trading Account (DUK106239) - Port 4002 - ClientID 204

Examples:
  %(prog)s --account cash1
  %(prog)s --account margin --interval 5
  %(prog)s --account paper
        """
    )

    parser.add_argument(
        '--account',
        type=str,
        required=True,
        choices=list(ACCOUNT_CONFIGS.keys()),
        help='Account profile to monitor (cash1, margin, or paper)'
    )

    parser.add_argument(
        '--interval',
        type=int,
        default=DEFAULT_REFRESH_INTERVAL,
        help=f'Update interval in seconds (default: {DEFAULT_REFRESH_INTERVAL})'
    )

    return parser.parse_args()


def main():
    """Entry point for the script."""

    # Parse command-line arguments
    args = parse_arguments()

    # Get account configuration
    config = ACCOUNT_CONFIGS[args.account]

    # Display startup banner
    print("\n" + "=" * 100)
    print("IB GATEWAY ACCOUNT MONITOR")
    print("=" * 100)
    print(f"Profile:         {args.account}")
    print(f"Description:     {config['description']}")
    print(f"Account:         {config['account_number']}")
    print(f"Port:            {config['port']}")
    print(f"Client ID:       {config['client_id']}")
    print(f"Update Interval: {args.interval} seconds")
    print(f"Press Ctrl+C to stop")
    print("=" * 100 + "\n")

    # Create monitor instance with configuration
    monitor = PositionMonitor(
        account_number=config['account_number'],
        host=IB_GATEWAY_HOST,
        port=config['port'],
        client_id=config['client_id'],
        refresh_interval=args.interval,
        log_level=LOG_LEVEL
    )

    loop = asyncio.get_event_loop()

    try:
        loop.run_until_complete(monitor.run())
    except KeyboardInterrupt:
        print(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] User interrupted. Shutting down...")
    except Exception as e:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Cleaning up...")

        # Gracefully disconnect if still connected
        if hasattr(monitor, 'ib') and monitor.ib.isConnected():
            if not loop.is_closed():
                loop.run_until_complete(monitor.ib.disconnect())

        # Close event loop
        if not loop.is_closed():
            loop.close()

        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Script terminated.")


if __name__ == '__main__':
    main()
