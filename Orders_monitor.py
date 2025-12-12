#!/usr/bin/env python3
"""
IB Gateway Orders and Trades Monitor
Displays open orders, completed orders, and executions in formatted tables.
Updates every 3 seconds by default.

Usage:
    ./Orders_monitor.py --account cash1                    # Default: 24 hours history
    ./Orders_monitor.py --account margin --past-time 48    # 48 hours history
    ./Orders_monitor.py --account paper --interval 5       # Custom refresh interval
    ./Orders_monitor.py --account cash1 --past-time 168    # Max: 7 days (168 hours)
"""

import asyncio
import argparse
import sys
import os
import subprocess
import pandas as pd
from ib_insync import IB, OrderStatus
import time
from tabulate import tabulate
import logging
from datetime import datetime, timedelta, timezone

# ===================================
# CONFIGURATION
# ===================================
ACCOUNT_CONFIGS = {
    'cash1': {
        'account_number': 'U18283054',
        'port': 4001,
        'client_id': 205,  # Unique ID for orders monitor
        'description': 'Live Cash Account 1'
    },
    'margin': {
        'account_number': 'U22541307',
        'port': 4001,
        'client_id': 206,
        'description': 'Live Margin Account'
    },
    'paper': {
        'account_number': 'DUK106239',
        'port': 4002,
        'client_id': 207,
        'description': 'Paper Trading Account'
    }
}

# Connection defaults
IB_GATEWAY_HOST = "127.0.0.1"
DEFAULT_REFRESH_INTERVAL = 3  # Seconds
DEFAULT_PAST_TIME = 24  # Hours
MAX_PAST_TIME = 168  # Hours (7 days maximum)
LOG_LEVEL = logging.WARNING

# ===================================
# END CONFIGURATION
# ===================================


def find_conflicting_process(client_id, script_name="Orders_monitor.py"):
    """
    Find if another process is using the same client ID.

    Args:
        client_id: The client ID to check for conflicts
        script_name: Name of the script to search for

    Returns:
        PID of conflicting process, or None if no conflict found
    """
    try:
        # Get all python processes
        result = subprocess.run(['ps', 'aux'], capture_output=True, text=True)
        for line in result.stdout.splitlines():
            if script_name in line and 'python' in line:
                parts = line.split()
                pid = int(parts[1])
                current_pid = os.getpid()

                # Skip current process
                if pid == current_pid:
                    continue

                # Check if this process is using the specified client ID
                if '--client-id' in line:
                    # Parse command line to extract client ID
                    for i, part in enumerate(parts):
                        if part == '--client-id' and i + 1 < len(parts):
                            try:
                                if int(parts[i + 1]) == client_id:
                                    return pid
                            except (ValueError, IndexError):
                                pass
                else:
                    # Using default client ID 206
                    if client_id == 206:
                        return pid
    except Exception:
        pass
    return None


def kill_process(pid):
    """
    Kill a process by PID.

    Args:
        pid: Process ID to kill

    Returns:
        True if successful, False otherwise
    """
    try:
        subprocess.run(['kill', str(pid)], check=True)
        return True
    except Exception:
        return False


class OrdersMonitor:
    """Monitor IBKR orders and trades, displaying them in formatted tables."""

    def __init__(self, account_number, host, port, client_id, refresh_interval, past_time_hours, log_file=None):
        """
        Initialize the orders monitor.

        Args:
            account_number: IBKR account number
            host: IB Gateway host address
            port: IB Gateway port
            client_id: Unique client ID for connection
            refresh_interval: Seconds between updates
            past_time_hours: Historical time window in hours
            log_file: Path to log file for debug output (None = no logging)
        """
        self.ib = IB()
        self.account = account_number
        self.host = host
        self.port = port
        self.client_id = client_id
        self.refresh_interval = refresh_interval
        self.past_time_hours = past_time_hours
        self.log_file = log_file

        # Setup logging to file if specified
        if log_file:
            # Configure logging to write to file only (not console)
            logging.basicConfig(
                level=logging.INFO,
                format='%(asctime)s - %(levelname)s - %(message)s',
                handlers=[
                    logging.FileHandler(log_file, mode='w')  # Overwrite on each run
                ]
            )
            self.logger = logging.getLogger(__name__)
            self.logger.info(f"=== Orders Monitor Debug Logging Started ===")
            self.logger.info(f"Account: {account_number}")
            self.logger.info(f"Port: {port}")
            self.logger.info(f"Client ID: {client_id}")
            self.logger.info(f"History Window: {past_time_hours} hours")
            self.logger.info("=" * 60)
        else:
            self.logger = None

    async def connect_ib(self):
        """Connect to IB Gateway/TWS with conflict detection."""
        try:
            print(f"Connecting to IB Gateway at {self.host}:{self.port} with ClientID {self.client_id}...")
            await self.ib.connectAsync(self.host, self.port, clientId=self.client_id, timeout=15)
            await asyncio.sleep(0.1)

            if self.ib.isConnected():
                print(f"✓ Successfully connected to IB Gateway")
                print(f"✓ Monitoring account: {self.account}")

                # Enable automatic open order updates from all clients
                # This ensures we receive ALL open orders, including those placed by other clients
                self.ib.reqAutoOpenOrders(True)

                # Register event handlers to capture order status updates
                # This ensures cancelled orders are tracked in real-time
                self.ib.orderStatusEvent += self.on_order_status

                print()
                return True
            else:
                print("✗ Connection failed: isConnected() returned False")
                return False

        except asyncio.TimeoutError:
            # Check if this is a client ID conflict by examining the log file
            if self.log_file:
                # Log file exists - check for client ID conflict message
                try:
                    with open(self.log_file, 'r') as f:
                        log_content = f.read()
                        if "clientid" in log_content.lower() and "already in use" in log_content.lower():
                            # This is a client ID conflict, not a real timeout
                            print(f"  Detected client ID conflict in log file")
                            should_retry = await self.handle_client_id_conflict()
                            if should_retry:
                                return await self.connect_ib()
                            else:
                                return False
                except Exception as e:
                    pass

            # Real timeout or can't check logs
            print(f"✗ Connection timed out after 15 seconds")
            # Still check for conflicting process as a fallback
            conflicting_pid = find_conflicting_process(self.client_id)
            if conflicting_pid:
                print(f"  Note: Found existing process with same client ID (PID {conflicting_pid})")
                print(f"  This might be causing the connection issue.")
                print(f"  Consider killing it: kill {conflicting_pid}")
            return False
        except ConnectionRefusedError:
            print(f"✗ Connection refused. Ensure IB Gateway/TWS is running on {self.host}:{self.port}")
            return False
        except Exception as e:
            error_msg = str(e)
            # Check if this is a client ID conflict
            if "clientId" in error_msg.lower() or "peer closed" in error_msg.lower():
                # Client ID already in use
                should_retry = await self.handle_client_id_conflict()
                if should_retry:
                    # Retry connection after killing conflicting process
                    return await self.connect_ib()
                else:
                    return False
            else:
                print(f"✗ Connection error: {e}")
                import traceback
                traceback.print_exc()
                return False

    async def handle_client_id_conflict(self):
        """
        Handle the case where client ID is already in use.

        Returns:
            True if should retry connection, False otherwise
        """
        print(f"\n✗ Client ID {self.client_id} is already in use by another process")

        # Try to find the conflicting process
        conflicting_pid = find_conflicting_process(self.client_id)

        if conflicting_pid:
            print(f"  Found existing Orders_monitor.py process: PID {conflicting_pid}")
            response = input(f"  Kill process {conflicting_pid} and retry? (y/n): ").strip().lower()

            if response == 'y':
                print(f"  Killing process {conflicting_pid}...")
                if kill_process(conflicting_pid):
                    print(f"  ✓ Process killed successfully")
                    print(f"  Waiting 2 seconds for clean shutdown...")
                    await asyncio.sleep(2)
                    return True  # Signal to retry
                else:
                    print(f"  ✗ Failed to kill process {conflicting_pid}")
                    print(f"  Try manually: kill {conflicting_pid}")
                    return False
            else:
                print(f"  Suggestion: Run with different client ID using --client-id 208")
                return False
        else:
            print(f"  Could not find conflicting process automatically")
            print(f"  Try manually: pkill -f 'Orders_monitor.py'")
            print(f"  Or use a different client ID: --client-id 208")
            return False

    def on_order_status(self, trade):
        """Event handler for order status updates (including cancellations)."""
        # This handler is automatically called by ib_insync when order status changes
        # The trade object is already in self.ib.trades() cache and gets updated automatically
        # We don't need to do anything here - just having the handler registered ensures
        # the cache stays updated with cancelled orders
        if self.logger:
            self.logger.info("orderStatusEvent fired:")
            self.logger.info(f"  Order ID: {trade.order.orderId}")
            self.logger.info(f"  Symbol: {trade.contract.symbol if trade.contract else 'N/A'}")
            self.logger.info(f"  Status: {trade.orderStatus.status}")
            self.logger.info(f"  Account: {trade.order.account}")
            self.logger.info(f"  Filled: {trade.orderStatus.filled}/{trade.order.totalQuantity}")

    async def fetch_open_orders(self):
        """Fetch open orders directly from IB Gateway."""
        if not self.ib.isConnected():
            return []

        if self.logger:
            self.logger.info("fetch_open_orders() called")

        # Request fresh open orders directly from IB Gateway
        # Use return value instead of cache to avoid stale order status
        all_trades = await self.ib.reqAllOpenOrdersAsync()

        if self.logger:
            self.logger.info(f"Total trades from API: {len(all_trades)}")

            # Log all statuses to identify Inactive orders
            status_counts = {}
            for t in all_trades:
                status = t.orderStatus.status
                status_counts[status] = status_counts.get(status, 0) + 1

                # Special logging for Inactive orders
                if status == 'Inactive':
                    self.logger.info(f"INACTIVE ORDER FOUND: Order {t.order.orderId}, "
                                  f"Symbol {t.contract.symbol if t.contract else 'N/A'}, "
                                  f"Account {t.order.account}")
                else:
                    self.logger.info(f"  - Order {t.order.orderId}: {t.contract.symbol if t.contract else 'N/A'} "
                          f"Status={status} Account={t.order.account}")

            self.logger.info(f"Status breakdown: {status_counts}")

        # Filter by account and exclude done states
        # NOTE: Inactive orders have status NOT IN DoneStates, so they WILL appear here
        account_trades = [
            t for t in all_trades
            if t.order.account == self.account
            and t.orderStatus.status not in OrderStatus.DoneStates
        ]

        if self.logger:
            self.logger.info(f"After filtering for account={self.account} and NOT in DoneStates:")
            self.logger.info(f"Open orders found: {len(account_trades)}")
            for t in account_trades:
                self.logger.info(f"  - Order {t.order.orderId}: {t.contract.symbol if t.contract else 'N/A'} "
                      f"Status={t.orderStatus.status}")

        return account_trades

    async def fetch_completed_orders(self):
        """Fetch completed orders directly from IB Gateway (includes cancelled orders)."""
        if not self.ib.isConnected():
            return []

        if self.logger:
            self.logger.info("fetch_completed_orders() called")
            self.logger.info(f"Cutoff time: {datetime.now(timezone.utc) - timedelta(hours=self.past_time_hours)}")

        # Request completed orders directly from IB Gateway
        # Use return value instead of cache to avoid stale order status
        all_trades = await self.ib.reqCompletedOrdersAsync(apiOnly=False)

        if self.logger:
            self.logger.info(f"Total trades from API: {len(all_trades)}")
            self.logger.info(f"OrderStatus.DoneStates = {OrderStatus.DoneStates}")
            self.logger.info("Analyzing all trades:")
            for t in all_trades:
                last_log_time = t.log[-1].time if t.log else None
                self.logger.info(f"  - Order {t.order.orderId}: {t.contract.symbol if t.contract else 'N/A'}")
                self.logger.info(f"    Status: {t.orderStatus.status} | Account: {t.order.account}")
                self.logger.info(f"    Last log time: {last_log_time}")
                self.logger.info(f"    In DoneStates? {t.orderStatus.status in OrderStatus.DoneStates}")
                self.logger.info(f"    Matches account? {t.order.account == self.account}")

        # Filter by account, done states, and time window
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=self.past_time_hours)

        filtered_trades = []
        for trade in all_trades:
            # Check if order is in done states (Filled, Cancelled, ApiCancelled)
            if trade.orderStatus.status not in OrderStatus.DoneStates:
                if self.logger:
                    self.logger.info(f"Skipping order {trade.order.orderId}: status '{trade.orderStatus.status}' not in DoneStates")
                continue

            # Check if order belongs to this account
            if trade.order.account != self.account:
                if self.logger:
                    self.logger.info(f"Skipping order {trade.order.orderId}: account '{trade.order.account}' != '{self.account}'")
                continue

            # Check if order is within time window
            # Use last log entry time (completion/cancellation time)
            if trade.log:
                completion_time = trade.log[-1].time
                if completion_time >= cutoff_time:
                    if self.logger:
                        self.logger.info(f"Including order {trade.order.orderId}: within time window")
                    filtered_trades.append(trade)
                else:
                    if self.logger:
                        self.logger.info(f"Skipping order {trade.order.orderId}: outside time window ({completion_time} < {cutoff_time})")
            else:
                # Orders without log entries are included (assume recent if in cache)
                # This happens when orders are retrieved from IB API after being cancelled/filled
                # rather than being tracked in real-time from placement
                if self.logger:
                    self.logger.info(f"Including order {trade.order.orderId}: no log entries (assuming recent)")
                filtered_trades.append(trade)

        if self.logger:
            self.logger.info(f"Completed orders found: {len(filtered_trades)}")

        return filtered_trades

    def fetch_fills(self):
        """Fetch fills/executions and filter by time window."""
        if not self.ib.isConnected():
            return []

        # Get all fills from current session
        all_fills = self.ib.fills()

        # Filter by account and time window
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=self.past_time_hours)

        filtered_fills = [
            f for f in all_fills
            if f.execution
            and f.execution.acctNumber == self.account
            and f.execution.time
            and f.execution.time >= cutoff_time
        ]

        return filtered_fills

    async def fetch_executions(self):
        """Fetch execution details from IB for the account and time window."""
        if not self.ib.isConnected():
            return []

        # Create execution filter for the account
        from ib_insync import ExecutionFilter

        # Calculate time filter (last N hours)
        time_str = (datetime.now() - timedelta(hours=self.past_time_hours)).strftime('%Y%m%d %H:%M:%S')

        filter = ExecutionFilter()
        filter.acctCode = self.account
        filter.time = time_str

        if self.logger:
            self.logger.info(f"fetch_executions() called with time filter: {time_str}")

        # Request executions
        executions = await self.ib.reqExecutionsAsync(filter)

        if self.logger:
            self.logger.info(f"Fetched {len(executions)} executions from IB")
            for exec_detail in executions:
                self.logger.info(f"  Execution: OrderID={exec_detail.execution.orderId}, "
                               f"Symbol={exec_detail.contract.symbol}, "
                               f"Time={exec_detail.execution.time}")

        return executions

    def build_execution_map(self, executions):
        """Build mapping from executions to extract order IDs and timestamps."""
        # Group executions by order ID
        orders_map = {}

        for exec_detail in executions:
            exec_obj = exec_detail.execution
            order_id = exec_obj.orderId

            if order_id not in orders_map:
                orders_map[order_id] = {
                    'order_id': order_id,
                    'symbol': exec_detail.contract.symbol,
                    'action': exec_obj.side,  # BOT or SLD
                    'executions': [],
                    'first_time': None,
                    'last_time': None
                }

            orders_map[order_id]['executions'].append(exec_obj)

            # Track earliest and latest execution times
            if orders_map[order_id]['first_time'] is None or exec_obj.time < orders_map[order_id]['first_time']:
                orders_map[order_id]['first_time'] = exec_obj.time

            if orders_map[order_id]['last_time'] is None or exec_obj.time > orders_map[order_id]['last_time']:
                orders_map[order_id]['last_time'] = exec_obj.time

        if self.logger:
            self.logger.info(f"Built execution map with {len(orders_map)} unique orders")
            for order_id, data in orders_map.items():
                total_qty = sum(e.shares for e in data['executions'])
                self.logger.info(f"  Order {order_id}: {data['symbol']} {data['action']} "
                               f"{total_qty} shares, {len(data['executions'])} executions")

        return orders_map

    def convert_utc_to_local(self, dt):
        """
        Convert UTC datetime to local timezone.

        Args:
            dt: datetime object (assumed to be UTC if no tzinfo)

        Returns:
            datetime object in local timezone, or None if dt is None
        """
        if dt is None:
            return None

        # If datetime is naive (no timezone info), assume it's UTC
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        # Convert to local timezone
        local_dt = dt.astimezone()

        return local_dt

    def match_order_to_executions(self, trade, execution_map):
        """
        Match a completed order to execution data to get real order ID and timestamps.

        Returns: (order_id, placed_time, completed_time) or (0, None, None) if no match
        """
        contract = trade.contract
        order = trade.order
        status = trade.orderStatus

        # Convert action to execution side (BUY->BOT, SELL->SLD)
        exec_side = 'BOT' if order.action == 'BUY' else 'SLD'

        if self.logger:
            self.logger.info(f"Matching order: {contract.symbol} {order.action} "
                           f"{status.filled} shares (status: {status.status})")

        # Find matching executions by symbol and side
        matches = []
        for order_id, exec_data in execution_map.items():
            if (exec_data['symbol'] == contract.symbol and
                exec_data['action'] == exec_side):

                # Calculate total executed quantity
                total_qty = sum(e.shares for e in exec_data['executions'])

                if self.logger:
                    self.logger.info(f"  Checking order {order_id}: {exec_data['symbol']} "
                                   f"{exec_data['action']} {total_qty} shares")

                # For historical completed orders, status.filled may be 0 even for filled orders
                # Match if: exact quantity match OR (status is Filled and filled=0)
                quantity_matches = (abs(total_qty - status.filled) < 1 or
                                   (status.status == 'Filled' and status.filled == 0))

                if quantity_matches:
                    matches.append(exec_data)
                    if self.logger:
                        self.logger.info(f"    ✓ Match found!")

        if matches:
            # If multiple matches, pick the most recent one
            best_match = max(matches, key=lambda x: x['last_time'])
            if self.logger:
                self.logger.info(f"  Best match: Order {best_match['order_id']}")
            return (best_match['order_id'],
                    best_match['first_time'],
                    best_match['last_time'])

        # No match found
        if self.logger:
            self.logger.info(f"  No match found for {contract.symbol} {order.action}")
        return (0, None, None)

    def extract_placement_time(self, trade):
        """
        Extract order placement time from trade log or fills.

        Priority:
        1. Trade log 'Submit' entry (real-time tracked orders)
        2. First fill execution time (historical filled orders)
        3. None (cancelled orders without fills)
        """
        # First try trade log (for real-time tracked orders)
        if trade.log:
            for log_entry in trade.log:
                if 'Submit' in log_entry.status:
                    return log_entry.time
            return trade.log[0].time

        # Fallback to first fill execution time (for historical filled orders)
        if trade.fills:
            earliest_fill = min(trade.fills, key=lambda f: f.execution.time)
            return earliest_fill.execution.time

        # No data available (cancelled orders, etc.)
        return None

    def extract_completion_time(self, trade):
        """
        Extract order completion time from trade log or fills.

        Priority:
        1. Last trade log entry (real-time tracked orders)
        2. Last fill execution time (historical filled orders)
        3. None (cancelled orders without fills)
        """
        # First try trade log (for real-time tracked orders)
        if trade.log:
            return trade.log[-1].time

        # Fallback to last fill execution time (for historical filled orders)
        if trade.fills:
            latest_fill = max(trade.fills, key=lambda f: f.execution.time)
            return latest_fill.execution.time

        # No data available (cancelled orders, etc.)
        return None

    def build_open_orders_table(self, open_trades):
        """Build DataFrame from open orders data."""
        orders_data = []

        for trade in open_trades:
            order = trade.order
            contract = trade.contract
            status = trade.orderStatus

            # Determine price to display based on order type
            if order.orderType == 'MKT':
                price_display = 'MKT'
            elif order.orderType in ['PEG MID', 'PEGMID']:
                price_display = 'PEG MID'
            elif order.orderType in ['STP', 'STP LMT']:
                # For stop orders, show stop price (auxPrice)
                if order.auxPrice and order.auxPrice != float('inf'):
                    price_display = f"${order.auxPrice:.2f}"
                else:
                    price_display = 'N/A'
            else:
                # For limit orders, show limit price
                if order.lmtPrice and order.lmtPrice != float('inf'):
                    price_display = f"${order.lmtPrice:.2f}"
                else:
                    price_display = 'N/A'

            # Get status information
            order_status = status.status if status else 'Unknown'
            filled_qty = status.filled if status else 0
            remaining_qty = status.remaining if status else order.totalQuantity
            avg_fill_price = status.avgFillPrice if status and status.avgFillPrice else 0.0

            orders_data.append({
                'Order ID': order.orderId,
                'Symbol': contract.symbol,
                'Action': order.action,
                'Qty': round(order.totalQuantity),
                'Order Type': order.orderType,
                'Limit Price': price_display,
                'Status': order_status,
                'Filled': round(filled_qty),
                'Remaining': round(remaining_qty),
                'Avg Price': avg_fill_price
            })

        # Create DataFrame
        if orders_data:
            df = pd.DataFrame(orders_data)
        else:
            # Empty DataFrame with columns
            df = pd.DataFrame(columns=['Order ID', 'Symbol', 'Action', 'Qty', 'Order Type',
                                      'Limit Price', 'Status', 'Filled', 'Remaining', 'Avg Price'])

        return df

    def build_completed_orders_table(self, completed_trades, execution_map):
        """Build DataFrame from completed orders with execution-based timestamps."""
        orders_data = []

        for trade in completed_trades:
            order = trade.order
            contract = trade.contract
            status = trade.orderStatus

            # Determine price to display based on order type
            if order.orderType == 'MKT':
                price_display = 'MKT'
            elif order.orderType in ['PEG MID', 'PEGMID']:
                price_display = 'PEG MID'
            elif order.orderType in ['STP', 'STP LMT']:
                if order.auxPrice and order.auxPrice != float('inf'):
                    price_display = f"${order.auxPrice:.2f}"
                else:
                    price_display = 'N/A'
            else:
                if order.lmtPrice and order.lmtPrice != float('inf'):
                    price_display = f"${order.lmtPrice:.2f}"
                else:
                    price_display = 'N/A'

            # Get status information
            order_status = status.status if status else 'Unknown'
            filled_qty = status.filled if status else 0
            avg_fill_price = status.avgFillPrice if status and status.avgFillPrice else 0.0

            # Match order to executions for accurate order ID and timestamps
            if status.status == 'Filled':
                # Try to get real order ID and timestamps from executions
                # (filled_qty may be 0 for historical orders, so don't check it)
                order_id, placed_time, completed_time = self.match_order_to_executions(trade, execution_map)

                # If no match found, fall back to existing extraction logic
                if order_id == 0:
                    order_id = order.orderId if order.orderId else 0
                    placed_time = self.extract_placement_time(trade)
                    completed_time = self.extract_completion_time(trade)
            elif status.status in ('Cancelled', 'ApiCancelled'):
                # For cancelled orders, try execution data first, fall back to order object
                order_id, placed_time, completed_time = self.match_order_to_executions(trade, execution_map)

                # If no executions (order cancelled before any fills), use what we have
                if order_id == 0:
                    order_id = order.orderId if order.orderId else 0
                    # For cancelled orders without fills, we may not have timestamps
                    placed_time = self.extract_placement_time(trade)
                    completed_time = self.extract_completion_time(trade)
            else:
                # Fallback to existing extraction logic
                order_id = order.orderId if order.orderId else 0
                placed_time = self.extract_placement_time(trade)
                completed_time = self.extract_completion_time(trade)

            # Convert UTC times to local timezone before formatting
            placed_time_local = self.convert_utc_to_local(placed_time)
            completed_time_local = self.convert_utc_to_local(completed_time)

            # Format times
            placed_str = placed_time_local.strftime('%Y-%m-%d %H:%M:%S') if placed_time_local else 'N/A'
            completed_str = completed_time_local.strftime('%Y-%m-%d %H:%M:%S') if completed_time_local else 'N/A'

            orders_data.append({
                'Order ID': order_id,
                'Symbol': contract.symbol,
                'Action': order.action,
                'Qty': round(order.totalQuantity),
                'Order Type': order.orderType,
                'Limit Price': price_display,
                'Status': order_status,
                'Filled': round(filled_qty),
                'Avg Price': avg_fill_price,
                'Placed At': placed_str,
                'Completed At': completed_str
            })

        # Create DataFrame
        if orders_data:
            df = pd.DataFrame(orders_data)
            # Sort by completion time (most recent first)
            df = df.sort_values(by='Completed At', ascending=False)
        else:
            # Empty DataFrame with columns
            df = pd.DataFrame(columns=['Order ID', 'Symbol', 'Action', 'Qty', 'Order Type',
                                      'Limit Price', 'Status', 'Filled', 'Avg Price',
                                      'Placed At', 'Completed At'])

        return df

    def build_fills_table(self, fills):
        """Build DataFrame from fills/executions data."""
        fills_data = []

        for fill in fills:
            execution = fill.execution
            contract = fill.contract
            commission_report = fill.commissionReport

            # Convert execution time from UTC to local timezone
            exec_time_local = self.convert_utc_to_local(execution.time)

            fills_data.append({
                'Exec ID': execution.execId,
                'Order ID': execution.orderId,
                'Symbol': contract.symbol,
                'Time': exec_time_local.strftime('%Y-%m-%d %H:%M:%S') if exec_time_local else 'N/A',
                'Side': execution.side,
                'Shares': round(execution.shares),
                'Price': execution.price,
                'Commission': commission_report.commission if commission_report else 0.0,
                'Realized P&L': commission_report.realizedPNL if commission_report else 0.0
            })

        # Create DataFrame
        if fills_data:
            df = pd.DataFrame(fills_data)
            # Sort by time (most recent first)
            df = df.sort_values(by='Time', ascending=False)
        else:
            # Empty DataFrame with columns
            df = pd.DataFrame(columns=['Exec ID', 'Order ID', 'Symbol', 'Time', 'Side',
                                      'Shares', 'Price', 'Commission', 'Realized P&L'])

        return df

    def format_open_orders_output(self, df):
        """Format the open orders table for display."""
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')

        output = []
        output.append("=" * 120)
        output.append(f"OPEN ORDERS - {timestamp} (Account: {self.account})")
        output.append("=" * 120)

        if not df.empty:
            # Format the DataFrame for display
            df_display = df.copy()

            # Format avg price column
            df_display['Avg Price'] = df_display['Avg Price'].apply(
                lambda x: f"${x:,.2f}" if x > 0 else "$0.00"
            )

            # Create table using tabulate
            table = tabulate(df_display, headers='keys', tablefmt='psql', showindex=False)
            output.append(table)

            # Show breakdown by status including Inactive count
            inactive_count = len(df[df['Status'] == 'Inactive'])
            output.append(f"{len(df)} open order{'s' if len(df) != 1 else ''} found" +
                         (f" ({inactive_count} inactive)" if inactive_count > 0 else ""))
        else:
            output.append("No open orders found.")

        output.append("=" * 120)
        output.append("")  # Empty line for separation

        return "\n".join(output)

    def format_completed_orders_output(self, df):
        """Format the completed orders table for display."""
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')

        output = []
        output.append("=" * 150)
        output.append(f"COMPLETED ORDERS (Last {self.past_time_hours} Hours) - {timestamp}")
        output.append("=" * 150)

        if not df.empty:
            # Format the DataFrame for display
            df_display = df.copy()

            # Format avg price column
            df_display['Avg Price'] = df_display['Avg Price'].apply(
                lambda x: f"${x:,.2f}" if x > 0 else "$0.00"
            )

            # Create table using tabulate
            table = tabulate(df_display, headers='keys', tablefmt='psql', showindex=False)
            output.append(table)
            output.append(f"{len(df)} completed order{'s' if len(df) != 1 else ''} in last {self.past_time_hours} hours")
        else:
            output.append(f"No completed orders in last {self.past_time_hours} hours.")

        output.append("=" * 150)
        output.append("")  # Empty line for separation

        return "\n".join(output)

    def format_fills_output(self, df):
        """Format the executions/fills table for display."""
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')

        output = []
        output.append("=" * 130)
        output.append(f"EXECUTIONS (Last {self.past_time_hours} Hours) - {timestamp}")
        output.append("=" * 130)

        if not df.empty:
            # Format the DataFrame for display
            df_display = df.copy()

            # Format numeric columns
            df_display['Price'] = df_display['Price'].apply(lambda x: f"${x:,.2f}")
            df_display['Commission'] = df_display['Commission'].apply(lambda x: f"${x:,.2f}")
            df_display['Realized P&L'] = df_display['Realized P&L'].apply(lambda x: f"${x:+,.2f}")

            # Create table using tabulate
            table = tabulate(df_display, headers='keys', tablefmt='psql', showindex=False)
            output.append(table)
            output.append(f"{len(df)} execution{'s' if len(df) != 1 else ''} in last {self.past_time_hours} hours")
        else:
            output.append(f"No executions in last {self.past_time_hours} hours.")

        output.append("=" * 130)
        output.append("")  # Empty line for separation

        # Add footer with refresh info
        output.append(f"REFRESH INTERVAL: {self.refresh_interval} seconds | HISTORY WINDOW: {self.past_time_hours} hours (max: {MAX_PAST_TIME}h) | Press Ctrl+C to stop")
        output.append("=" * 130)

        return "\n".join(output)

    async def monitor_loop(self):
        """Main monitoring loop - updates every refresh_interval seconds."""

        while self.ib.isConnected():
            try:
                # Fetch orders and executions concurrently
                open_trades, completed_trades, executions = await asyncio.gather(
                    self.fetch_open_orders(),
                    self.fetch_completed_orders(),
                    self.fetch_executions()
                )

                # Build execution mapping for order ID and timestamp resolution
                execution_map = self.build_execution_map(executions)

                # Fetch fills (synchronous - from cache)
                fills = self.fetch_fills()

                # Build all three DataFrames
                open_df = self.build_open_orders_table(open_trades)
                completed_df = self.build_completed_orders_table(completed_trades, execution_map)
                fills_df = self.build_fills_table(fills)

                # Format all three outputs
                open_output = self.format_open_orders_output(open_df)
                completed_output = self.format_completed_orders_output(completed_df)
                fills_output = self.format_fills_output(fills_df)

                # Print all three tables together (atomic display)
                print(open_output)
                print(completed_output)
                print(fills_output)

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
            print("Starting orders monitor...")

            # Wait briefly for initial order data to populate cache
            print("Waiting for initial data...")
            await asyncio.sleep(1.0)
            print()

            # Run monitoring loop
            await self.monitor_loop()
        else:
            print("Could not connect to IB Gateway. Exiting.")

        # Cleanup
        if self.ib.isConnected():
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Disconnecting from IB...")
            self.ib.disconnect()

        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Orders monitor stopped.")


def parse_arguments():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description='IB Gateway Orders and Trades Monitor',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --account U22541307                                  # Live account, default 24h history
  %(prog)s --account DUK106239 --port 4002                      # Paper account
  %(prog)s --account U18283054 --past-time 48 --log debug.log   # 48h history with logging
  %(prog)s --account U22541307 --log /tmp/orders.log            # Log to specific path

Port Guide:
  4001 - IB Gateway Live Trading
  4002 - IB Gateway Paper Trading
  7496 - TWS Live Trading
  7497 - TWS Paper Trading
        """
    )

    parser.add_argument(
        '--account',
        type=str,
        required=True,
        help='IBKR account number (e.g., U22541307, DUK106239)'
    )

    parser.add_argument(
        '--port',
        type=int,
        default=4001,
        help='IB Gateway port (default: 4001 for live, use 4002 for paper)'
    )

    parser.add_argument(
        '--client-id',
        type=int,
        default=206,
        help='Unique client ID for connection (default: 206)'
    )

    parser.add_argument(
        '--interval',
        type=int,
        default=DEFAULT_REFRESH_INTERVAL,
        help=f'Update interval in seconds (default: {DEFAULT_REFRESH_INTERVAL})'
    )

    parser.add_argument(
        '--past-time',
        type=int,
        default=DEFAULT_PAST_TIME,
        help=f'Historical time window in hours (default: {DEFAULT_PAST_TIME}, max: {MAX_PAST_TIME})'
    )

    parser.add_argument(
        '--log',
        type=str,
        default=None,
        help='Enable debug logging to specified file (e.g., --log orders_debug.log)'
    )

    return parser.parse_args()


def main():
    """Entry point for the script."""

    # Parse command-line arguments
    args = parse_arguments()

    # Validate past-time argument
    if args.past_time < 1 or args.past_time > MAX_PAST_TIME:
        print(f"✗ Error: --past-time must be between 1 and {MAX_PAST_TIME} hours")
        sys.exit(1)

    # Set up logging if --log specified
    log_file = args.log

    # Display startup banner
    print("\n" + "=" * 100)
    print("IB GATEWAY ORDERS AND TRADES MONITOR")
    print("=" * 100)
    print(f"Account:         {args.account}")
    print(f"Port:            {args.port}")
    print(f"Client ID:       {args.client_id}")
    print(f"Update Interval: {args.interval} seconds")
    print(f"History Window:  {args.past_time} hours")
    print(f"Log File:        {log_file if log_file else 'None (logging disabled)'}")
    print(f"Press Ctrl+C to stop")
    print("=" * 100 + "\n")

    # Create monitor instance with configuration
    monitor = OrdersMonitor(
        account_number=args.account,
        host=IB_GATEWAY_HOST,
        port=args.port,
        client_id=args.client_id,
        refresh_interval=args.interval,
        past_time_hours=args.past_time,
        log_file=log_file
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
