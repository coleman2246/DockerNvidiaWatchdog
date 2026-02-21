# Docker NVIDIA GPU Watchdog

A lightweight Python watchdog that monitors a Docker container for GPU accessibility issues and automatically restarts it when the NVIDIA driver fails. Includes Discord notifications when max restart limit is reached.

## Features

- 🔍 **Periodic GPU Health Checks** - Runs `nvidia-smi` inside your container to verify GPU access
- 🔄 **Automatic Container Restart** - Restarts the container when GPU errors are detected
- 🛑 **Restart Limit Protection** - Stops after N failed attempts to prevent restart loops
- 💬 **Discord Notifications** - Alerts you via Discord when manual intervention is needed
- 📝 **Detailed Logging** - Clear logs of all checks, restarts, and errors

## Quick Start

### Local Testing

```bash
# 1. Configure
cp .env.example .env
nano .env

# 2. Run locally
chmod +x run.sh
./run.sh
```

### Deploy to Server

```bash
# 1. Copy folder to server
scp -r DockerNvidiaWatchdog user@your-server:/tmp/

# 2. SSH to server and run deploy script
ssh user@your-server
sudo /tmp/DockerNvidiaWatchdog/deploy.sh
```

The deploy script will:
- Install files to `/opt/gpu-watchdog`
- Set up systemd service
- Start the watchdog

Deploy commands:
```bash
sudo ./deploy.sh install   # Install and start (default)
sudo ./deploy.sh uninstall # Remove the service
sudo ./deploy.sh status    # Check service status
sudo ./deploy.sh logs      # Follow logs
```

## Manual Installation

For production use, run as a systemd service:

```bash
# Copy files to system location
sudo mkdir -p /opt/gpu-watchdog
sudo cp gpu_watchdog.py run.sh /opt/gpu-watchdog/
sudo cp .env /opt/gpu-watchdog/
sudo chmod +x /opt/gpu-watchdog/run.sh

# Install systemd service
sudo cp gpu-watchdog.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable gpu-watchdog
sudo systemctl start gpu-watchdog

# Check status
sudo systemctl status gpu-watchdog
sudo journalctl -u gpu-watchdog -f
```

## Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `WATCHDOG_CONTAINER_NAME` | Yes | - | Name of the Docker container to monitor |
| `WATCHDOG_CHECK_INTERVAL` | No | 60 | Seconds between GPU health checks |
| `WATCHDOG_MAX_RESTARTS` | No | 5 | Max restart attempts before giving up |
| `WATCHDOG_DISCORD_WEBHOOK` | No | - | Discord webhook URL for notifications |
| `WATCHDOG_NVIDIA_SMI_TIMEOUT` | No | 10 | Timeout for nvidia-smi command |
| `WATCHDOG_RESTART_COOLDOWN` | No | 30 | Seconds to wait between restart attempts |

## Getting a Discord Webhook URL

1. Open your Discord server settings
2. Go to **Integrations** → **Webhooks**
3. Click **New Webhook**
4. Choose a channel and copy the webhook URL
5. Paste it in your `.env` file

## How It Works

1. Every `WATCHDOG_CHECK_INTERVAL` seconds, the watchdog runs `nvidia-smi` inside your container
2. If `nvidia-smi` returns an error ("unknown error", "NVML error", etc.), the watchdog:
   - Increments the restart counter
   - Stops and starts the container
   - Verifies GPU is accessible after restart
3. If the container fails to recover after `WATCHDOG_MAX_RESTARTS` attempts:
   - Sends a Discord notification
   - Exits (does not attempt further restarts)
4. If GPU recovers after restart, the counter resets and monitoring continues silently

## Logs

When running via systemd:
```bash
# View logs
sudo journalctl -u gpu-watchdog

# Follow logs in real-time
sudo journalctl -u gpu-watchdog -f
```

When running manually:
```bash
./run.sh 2>&1 | tee watchdog.log
```

## Requirements

- Python 3.7+
- Docker (with access to the target container)
- `docker` command available in PATH
- User must have permission to run docker commands

## Troubleshooting

**"Container not found" error**
- Verify `WATCHDOG_CONTAINER_NAME` matches exactly (`docker ps` to check)

**"Permission denied" error**
- Ensure your user is in the `docker` group: `sudo usermod -aG docker $USER`
- Or run as root for the systemd service

**Discord notifications not working**
- Verify the webhook URL is correct
- Check network connectivity to Discord
- Look for errors in the logs

## License

MIT
