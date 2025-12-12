#!/usr/bin/env python3
"""
IB Gateway Client Connection Monitor
Monitors and displays all client connections to IB Gateway/TWS.
Shows Client ID, PID, Script Name, Port, and connection status.
Updates every 30 seconds.
"""

import subprocess
import asyncio
import pandas as pd
import re
import os
import sys
import time
from tabulate import tabulate
from typing import List, Dict, Optional, Tuple

# ===================================
# CONFIGURATION
# ===================================
IB_GATEWAY_PORTS = [4001, 4002, 7495, 7496, 7497]  # Ports to monitor (Live, Paper, Custom Live, TWS Live, TWS Paper)
REFRESH_INTERVAL = 2  # Seconds between updates

# ===================================
# END CONFIGURATION
# ===================================

# ===================================
# LOGGING CONFIGURATION
# ===================================
# Create logs directory if needed
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
os.makedirs(LOG_DIR, exist_ok=True)

# Log filename with timestamp
LOG_FILE = os.path.join(LOG_DIR, f'IBG_clients_monitor_{time.strftime("%Y%m%d_%H%M%S")}.log')


class DualLogger:
    """Logger that writes to both console and file."""

    def __init__(self, log_file):
        self.terminal = sys.stdout
        self.log = open(log_file, 'a')

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
        self.log.flush()

    def flush(self):
        self.terminal.flush()
        self.log.flush()

    def close(self):
        self.log.close()


class IBGClientMonitor:
    """Monitor IB Gateway client connections and display in a formatted table."""

    def __init__(self):
        self.ib_ports = IB_GATEWAY_PORTS
        self.refresh_interval = REFRESH_INTERVAL

    def get_ib_connections(self) -> List[Dict]:
        """
        Get all active connections to IB Gateway ports using lsof.
        Returns list of connection info dicts.
        """
        connections = []

        try:
            # Build lsof command for all IB ports
            ports_str = ','.join(map(str, self.ib_ports))
            cmd = ['lsof', '-i', f':{ports_str}', '-P', '-n']

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)

            if result.returncode != 0:
                # lsof returns non-zero if no connections found - this is OK
                return connections

            # Parse lsof output
            lines = result.stdout.strip().split('\n')

            for line in lines:
                # Skip header line or empty lines
                if 'COMMAND' in line or not line.strip():
                    continue

                parts = line.split()
                if len(parts) < 9:
                    continue

                # Parse line format: COMMAND PID USER FD TYPE DEVICE SIZE/OFF NODE NAME [STATUS]
                command = parts[0]
                pid = parts[1]
                user = parts[2]

                # Connection info might be in parts[8] and parts[9], or just parts[8]
                # Example: "127.0.0.1:37616->127.0.0.1:4002" and "(ESTABLISHED)"
                connection_info = ' '.join(parts[8:])

                # Only include ESTABLISHED client connections (not listening sockets)
                if 'ESTABLISHED' not in connection_info:
                    continue

                # Skip IB Gateway itself (java) - we only want client processes
                if command == 'java':
                    continue

                # Parse connection info: "127.0.0.1:37616->127.0.0.1:4002 (ESTABLISHED)"
                # We want to extract local port and remote port
                match = re.search(r'(\d+\.\d+\.\d+\.\d+):(\d+)->(\d+\.\d+\.\d+\.\d+):(\d+)', connection_info)
                if match:
                    local_ip = match.group(1)
                    local_port = match.group(2)
                    remote_ip = match.group(3)
                    remote_port = match.group(4)

                    connections.append({
                        'pid': int(pid),
                        'command': command,
                        'user': user,
                        'local_port': int(local_port),
                        'remote_port': int(remote_port),
                        'status': 'ESTABLISHED'
                    })

        except subprocess.TimeoutExpired:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Warning: lsof command timed out")
        except FileNotFoundError:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Error: lsof command not found. Please install lsof.")
        except Exception as e:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Error getting IB connections: {e}")

        return connections

    def get_process_info(self, pid: int) -> Dict:
        """
        Get process information for a given PID.
        Returns dict with command line and working directory.
        """
        info = {
            'cmdline': '',
            'cwd': ''
        }

        try:
            # Get full command line from /proc/{pid}/cmdline
            cmdline_path = f'/proc/{pid}/cmdline'
            if os.path.exists(cmdline_path):
                with open(cmdline_path, 'r') as f:
                    cmdline = f.read().replace('\x00', ' ').strip()
                    info['cmdline'] = cmdline

            # Get working directory from /proc/{pid}/cwd
            cwd_path = f'/proc/{pid}/cwd'
            if os.path.exists(cwd_path):
                cwd = os.readlink(cwd_path)
                info['cwd'] = cwd

        except (FileNotFoundError, PermissionError, ProcessLookupError):
            # Process may have exited or we don't have permission
            pass
        except Exception as e:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Warning: Error getting process info for PID {pid}: {e}")

        return info

    def extract_client_id(self, pid: int, cmdline: str, cwd: str) -> Optional[int]:
        """
        Extract IB Client ID from process by parsing config files or script source.
        Returns Client ID or None if unable to determine.

        Priority order:
        1. Command-line arguments (--client-id or --client_id)
        2. Dictionary-based configs ('client_id': X)
        3. Sanic config files (IB_CLIENT_ID=X)
        4. Simple variable assignment (CLIENT_ID = X)
        """
        if not cmdline:
            return None

        try:
            # Case 0: Command-line arguments (highest priority)
            # Format: "--client-id 702" or "--client_id 702"
            match = re.search(r'--client[-_]id\s+(\d+)', cmdline)
            if match:
                return int(match.group(1))
            # Case 1: Sanic scripts with config file
            # Format: "python3 Sanic3.9.py ConfigSanic_Test_v3.9.txt"
            if 'Sanic' in cmdline and '.txt' in cmdline:
                # Extract config file name - improved regex to handle dots, hyphens, and underscores
                match = re.search(r'(Config[\w.-]+\.txt)', cmdline)
                if match:
                    config_file = match.group(1)
                    # Look for config file in cwd or in the Sanic directory
                    config_paths = [
                        os.path.join(cwd, config_file),
                        os.path.join('/home/tom/Documents/ibkr_scripts/02_sanic_server_TV', config_file)
                    ]

                    for config_path in config_paths:
                        if os.path.exists(config_path):
                            with open(config_path, 'r') as f:
                                content = f.read()
                                # Look for IB_CLIENT_ID=X
                                match = re.search(r'IB_CLIENT_ID\s*=\s*(\d+)', content)
                                if match:
                                    return int(match.group(1))

            # Case 2: Python scripts with CLIENT_ID variable
            # Format: "python3 position_monitor.py" or "python3 ./position_monitor.py"
            if 'python' in cmdline.lower() and '.py' in cmdline:
                # Extract script file name
                match = re.search(r'([\w_]+\.py)', cmdline)
                if match:
                    script_file = match.group(1)
                    # Look for script in cwd or common directories
                    # Use dynamic path based on this script's location
                    script_dir = os.path.dirname(os.path.abspath(__file__))
                    script_paths = [
                        os.path.join(cwd, script_file),
                        os.path.join(script_dir, script_file),
                        os.path.join('/home/tom/Documents/ibkr_scripts/03_IBgateway_scripts', script_file)
                    ]

                    for script_path in script_paths:
                        if os.path.exists(script_path):
                            with open(script_path, 'r') as f:
                                content = f.read()
                                # Look for CLIENT_ID = X (with possible spaces/comments)
                                match = re.search(r'CLIENT_ID\s*=\s*(\d+)', content)
                                if match:
                                    return int(match.group(1))

                                # Look for dictionary-based configs: 'client_id': 206,
                                match = re.search(r"['\"]client_id['\"]\s*:\s*(\d+)", content)
                                if match:
                                    return int(match.group(1))

        except (FileNotFoundError, PermissionError):
            pass
        except Exception as e:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Warning: Error extracting client ID for PID {pid}: {e}")

        return None

    def get_script_name(self, cmdline: str) -> str:
        """
        Extract a friendly script name from the command line.
        """
        if not cmdline:
            return "Unknown"

        # Extract Python script name - regex handles dots in filenames like Sanic3.9.py
        match = re.search(r'([A-Za-z_][\w.]*\.py)', cmdline)
        if match:
            script_name = match.group(1)

            # For Sanic scripts, add config descriptor
            if 'Sanic' in script_name:
                config_match = re.search(r'ConfigSanic_([\w.-]+)\.txt', cmdline)
                if config_match:
                    config_type = config_match.group(1)
                    return f"{script_name} ({config_type})"

            return script_name

        # Fallback: return first word of command
        return cmdline.split()[0] if cmdline else "Unknown"

    def build_connections_table(self, connections: List[Dict]) -> pd.DataFrame:
        """
        Build a formatted DataFrame from connection data.
        """
        table_data = []

        for conn in connections:
            pid = conn['pid']

            # Get process info
            proc_info = self.get_process_info(pid)
            cmdline = proc_info['cmdline']
            cwd = proc_info['cwd']

            # Extract client ID
            client_id = self.extract_client_id(pid, cmdline, cwd)
            client_id_str = str(client_id) if client_id is not None else "Unknown"

            # Determine port type
            port = conn['remote_port']
            if port == 4001:
                port_type = "4001 (Live)"
            elif port == 4002:
                port_type = "4002 (Paper)"
            elif port == 7495:
                port_type = "7495 (Live)"
            elif port == 7496:
                port_type = "7496 (TWS Live)"
            elif port == 7497:
                port_type = "7497 (TWS Paper)"
            else:
                port_type = str(port)

            table_data.append({
                'Client ID': client_id_str,
                'PID': pid,
                'Command': cmdline if cmdline else "Unknown",
                'Port': port_type,
                'Local Port': conn['local_port'],
                'Status': conn['status']
            })

        # Create DataFrame
        if table_data:
            df = pd.DataFrame(table_data)
            # Sort by Client ID (treating "Unknown" as high value)
            df['_sort_key'] = df['Client ID'].apply(lambda x: 9999 if x == "Unknown" else int(x))
            df = df.sort_values('_sort_key').drop('_sort_key', axis=1)
        else:
            df = pd.DataFrame(columns=['Client ID', 'PID', 'Command', 'Port', 'Local Port', 'Status'])

        return df

    def format_table_output(self, df: pd.DataFrame) -> str:
        """
        Format the DataFrame as a nice ASCII table.
        """
        timestamp = time.strftime('%Y-%m-%d %H:%M:%S')

        output = []
        output.append("=" * 120)
        output.append(f"IB GATEWAY CLIENT CONNECTIONS - {timestamp}")
        output.append("=" * 120)

        if not df.empty:
            table = tabulate(df, headers='keys', tablefmt='psql', showindex=False)
            output.append(table)
        else:
            output.append("No active client connections found.")
            output.append("")
            output.append("This could mean:")
            output.append("  • IB Gateway is not running")
            output.append("  • No clients are currently connected")
            output.append("  • lsof command failed or requires elevated privileges")

        return "\n".join(output)

    async def monitor_loop(self):
        """
        Main monitoring loop - updates every REFRESH_INTERVAL seconds.
        """
        while True:
            try:
                # Get all IB connections
                connections = self.get_ib_connections()

                # Build connections table
                df = self.build_connections_table(connections)

                # Format and display
                table_output = self.format_table_output(df)
                print(table_output)

                # Wait before next update
                await asyncio.sleep(self.refresh_interval)

            except KeyboardInterrupt:
                # Let the main handler deal with it
                raise
            except Exception as e:
                print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Error in monitor loop: {e}")
                import traceback
                traceback.print_exc()
                await asyncio.sleep(self.refresh_interval)

    async def run(self):
        """
        Main run method.
        """
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Starting IB Gateway Client Monitor...")
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Monitoring ports: {', '.join(map(str, self.ib_ports))}")
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Refresh interval: {self.refresh_interval} seconds")
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Press Ctrl+C to stop\n")

        # Run monitoring loop
        await self.monitor_loop()

        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Monitor stopped.")


def main():
    """Entry point for the script."""

    # Create log file and redirect stdout/stderr to both console and file
    logger = DualLogger(LOG_FILE)
    sys.stdout = logger
    sys.stderr = logger

    # Log command line as first row
    cmdline = ' '.join(sys.argv)
    print(f"Command: {cmdline}")
    print(f"Started: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Log file: {LOG_FILE}\n")

    print("=" * 120)
    print("IB GATEWAY CLIENT CONNECTION MONITOR")
    print("=" * 120)
    print(f"Monitoring IB Gateway/TWS client connections")
    print(f"Update Interval: {REFRESH_INTERVAL} seconds")
    print(f"Ports: {', '.join(map(str, IB_GATEWAY_PORTS))}")
    print(f"Press Ctrl+C to stop")
    print("=" * 120 + "\n")

    monitor = IBGClientMonitor()

    try:
        asyncio.run(monitor.run())
    except KeyboardInterrupt:
        print(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] User interrupted. Shutting down...")
    except Exception as e:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Script terminated.")
        logger.close()


if __name__ == '__main__':
    main()
