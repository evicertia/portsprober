# portsprober

A single-file Python script that generates Prometheus metrics for node-exporter's textfile collector, indicating whether specific ports on the local host are in LISTEN state.

**No external dependencies** - just Python 3.11+ standard library.

## Overview

This tool checks if configured TCP ports are listening on localhost (127.0.0.1) and outputs Prometheus-format metrics. These metrics can be collected by node-exporter's textfile collector and scraped by Prometheus for monitoring and alerting.

### Metric Format

```
node_listen{proto="tcp",port="22",err=""} 0      # Port is listening (OK)
node_listen{proto="tcp",port="9100",err="refused"} 1  # Port not listening (ERROR)
```

- **Value `0`**: Port check succeeded (port is listening)
- **Value `1`**: Port check failed (port is not listening)
- **Labels**:
  - `proto`: Protocol checked (currently only `tcp`)
  - `port`: Port number checked
  - `err`: Error type when failed (empty when OK)
    - `refused`: Connection refused (port not listening)
    - `timeout`: Connection timed out
    - `unreachable`: Network/host unreachable
    - `error`: Other errors

## Requirements

- Python 3.11 or higher (no external dependencies)

## Installation

Simply copy `portsprober.py` to your target machine:

```bash
# Download or copy the single file
curl -O https://raw.githubusercontent.com/your-org/portsprober/main/portsprober.py

# Make it executable (optional)
chmod +x portsprober.py
```

For development (includes pytest for testing):

```bash
git clone https://github.com/your-org/portsprober.git
cd portsprober
pip install -e ".[dev]"
```

## Configuration

Create a TOML configuration file listing the ports to check:

```toml
# config/ports.toml

[[check]]
proto = "tcp"
port = 22

[[check]]
proto = "tcp"
port = 9100

[[check]]
proto = "tcp"
port = 443
```

### Configuration Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `proto` | string | Yes | Protocol to check. Must be `tcp` (lowercase). |
| `port` | integer | Yes | Port number (1-65535). |

## Usage

### Basic Usage

```bash
# Output to stdout (default)
python portsprober.py -c config/ports.toml

# Or if made executable
./portsprober.py -c config/ports.toml
```

### Command-Line Options

```
usage: portsprober [-h] [-c CONFIG] [-o OUTPUT] [-t TIMEOUT] [-v]

Check if configured ports are listening on localhost and generate
Prometheus metrics for node-exporter textfile collector.

options:
  -h, --help            show this help message and exit
  -c CONFIG, --config CONFIG
                        Path to TOML configuration file (default: config/ports.toml)
  -o OUTPUT, --output OUTPUT
                        Path to output .prom file. If not specified, metrics are
                        written to stdout. When specified, uses atomic write.
  -t TIMEOUT, --timeout TIMEOUT
                        Connection timeout in seconds (default: 1.0)
  -v, --verbose         Enable verbose logging to stderr
```

### Examples

```bash
# Use custom config file
python portsprober.py --config /etc/portsprober/ports.toml

# Write to file (atomic write)
python portsprober.py --output /var/lib/node_exporter/textfile_collector/node_listen.prom

# Custom timeout and verbose logging
python portsprober.py --timeout 2.0 --verbose

# Full example with all options
python portsprober.py \
  --config /etc/portsprober/ports.toml \
  --output /var/lib/node_exporter/textfile_collector/node_listen.prom \
  --timeout 1.5 \
  --verbose
```

### Example Output

```
node_listen{proto="tcp",port="22",err=""} 0
node_listen{proto="tcp",port="443",err="refused"} 1
node_listen{proto="tcp",port="9100",err=""} 0
```

## Integration with node-exporter

### 1. Configure the textfile collector directory

node-exporter reads `.prom` files from a designated directory. Common locations:

- `/var/lib/node_exporter/textfile_collector/`
- `/var/lib/prometheus/node-exporter/`

Ensure the directory exists and has appropriate permissions:

```bash
sudo mkdir -p /var/lib/node_exporter/textfile_collector
sudo chown prometheus:prometheus /var/lib/node_exporter/textfile_collector
```

### 2. Enable textfile collector in node-exporter

Start node-exporter with the textfile collector enabled:

```bash
node_exporter --collector.textfile.directory=/var/lib/node_exporter/textfile_collector
```

Or add to your systemd unit file:

```ini
[Service]
ExecStart=/usr/bin/node_exporter \
    --collector.textfile.directory=/var/lib/node_exporter/textfile_collector
```

### 3. Schedule periodic execution

Use cron or a systemd timer to run the script periodically:

#### Using cron

```bash
# Run every minute
* * * * * /usr/bin/python3 /opt/portsprober/portsprober.py \
  --config /etc/portsprober/ports.toml \
  --output /var/lib/node_exporter/textfile_collector/node_listen.prom
```

#### Using systemd timer

Create `/etc/systemd/system/portsprober.service`:

```ini
[Unit]
Description=Port Listener Check for Prometheus

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /opt/portsprober/portsprober.py \
  --config /etc/portsprober/ports.toml \
  --output /var/lib/node_exporter/textfile_collector/node_listen.prom
User=prometheus
```

Create `/etc/systemd/system/portsprober.timer`:

```ini
[Unit]
Description=Run portsprober every minute

[Timer]
OnBootSec=10s
OnUnitActiveSec=1min

[Install]
WantedBy=timers.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now portsprober.timer
```

### 4. Verify in Prometheus

Once configured, you can query the metrics in Prometheus:

```promql
# Show all port check results
node_listen

# Show only failed checks
node_listen == 1

# Alert on ports that are down
ALERT PortDown
  IF node_listen == 1
  FOR 5m
  LABELS { severity = "critical" }
  ANNOTATIONS {
    summary = "Port {{ $labels.port }} is not listening",
    description = "{{ $labels.proto }}/{{ $labels.port }} has been down for more than 5 minutes. Error: {{ $labels.err }}"
  }
```

## Development

This project includes a Makefile for local development convenience.

### Quick Start

```bash
# Show available targets
make

# Set up environment and install dependencies
make install

# Run tests
make test

# Run the exporter locally
make run
```

### Available Makefile Targets

| Target | Description |
|--------|-------------|
| `help` | Show available targets (default) |
| `venv` | Create virtual environment in `.venv/` |
| `install` | Install package in editable mode with dev dependencies |
| `test` | Run pytest |
| `test-verbose` | Run pytest in verbose mode |
| `build` | Build Python package into `dist/` |
| `clean` | Remove `.venv/`, build artifacts, and caches |
| `run` | Run exporter locally, output to `/tmp/node_listen.prom` |

The `run` target executes the exporter with the sample configuration (`config/ports.toml`) and writes output to `/tmp/node_listen.prom` with verbose logging enabled.

## Running Tests

```bash
# Using Make (recommended)
make test

# Or manually:
# Install dev dependencies
pip install -e ".[dev]"

# Run all tests
pytest

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/test_config.py
```

## Limitations

1. **Connection-based check**: This tool uses TCP connection attempts as a proxy for determining if a port is in LISTEN state. It does not directly query the kernel's socket state (e.g., via `/proc/net/tcp`). This means:
   - A successful connection indicates the port is listening
   - A connection refused error indicates no service is listening
   - Firewall rules may affect results

2. **Localhost only**: Checks are performed against `127.0.0.1` only. Remote host checking is not supported.

3. **TCP only**: UDP port checking is not currently supported, as UDP is connectionless and cannot be reliably checked via connection attempts.

4. **No service autodiscovery**: Ports to check must be explicitly configured.

5. **Single-threaded**: Checks are performed sequentially. For many ports with long timeouts, execution time will increase linearly.

## License

BSD 2-Clause License. See [LICENSE](LICENSE) for details.
