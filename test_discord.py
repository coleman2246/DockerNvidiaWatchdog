#!/usr/bin/env python3
"""Test Discord webhook notifications."""

import json
import sys
from datetime import datetime
from urllib import request, error
from pathlib import Path


def load_env():
    """Load environment variables from .env file."""
    env_file = Path(__file__).parent / ".env"
    
    if not env_file.exists():
        print("Error: .env file not found!")
        print("Please copy .env.example to .env and configure it:")
        print("  cp .env.example .env")
        sys.exit(1)
    
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' in line:
                key, value = line.split('=', 1)
                import os
                os.environ[key] = value


def send_discord_message(webhook_url: str, title: str, message: str, color: int):
    """Send a Discord webhook message."""
    embed = {
        "title": title,
        "description": message,
        "color": color,
        "timestamp": datetime.utcnow().isoformat(),
        "footer": {
            "text": "GPU Watchdog Test"
        }
    }
    
    payload = {"embeds": [embed]}
    
    req = request.Request(
        webhook_url,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'Content-Type': 'application/json',
            'User-Agent': 'GPU-Watchdog/1.0'
        },
        method='POST'
    )
    
    try:
        with request.urlopen(req, timeout=10) as response:
            return response.status == 204
    except error.HTTPError as e:
        print(f"HTTP Error: {e.code} - {e.reason}")
        return False
    except Exception as e:
        print(f"Error: {e}")
        return False


def main():
    load_env()
    import os
    
    webhook_url = os.getenv('WATCHDOG_DISCORD_WEBHOOK')
    container_name = os.getenv('WATCHDOG_CONTAINER_NAME', 'test-container')
    max_restarts = os.getenv('WATCHDOG_MAX_RESTARTS', '5')
    
    if not webhook_url:
        print("Error: WATCHDOG_DISCORD_WEBHOOK not set in .env")
        sys.exit(1)
    
    print(f"Container: {container_name}")
    print(f"Max Restarts: {max_restarts}")
    print(f"Webhook: {webhook_url[:50]}...")
    print()
    
    # Test 1: Max Restarts Reached (Red alert)
    print("Test 1: Sending 'Max Restarts Reached' alert...")
    success = send_discord_message(
        webhook_url,
        title="🚨 GPU Watchdog - Max Restarts Reached",
        message=(
            f"Container: `{container_name}`\n"
            f"Failed after **{max_restarts}** restart attempts.\n"
            f"GPU appears to be inaccessible and manual intervention is required.\n\n"
            f"The watchdog has stopped attempting restarts."
        ),
        color=0xFF0000  # Red
    )
    print("✅ Success!" if success else "❌ Failed!")
    print()
    
    # Test 2: Warning - Container Not Running (Orange)
    print("Test 2: Sending 'Container Not Running' warning...")
    success = send_discord_message(
        webhook_url,
        title="⚠️ GPU Watchdog - Container Not Running",
        message=f"Container `{container_name}` is not running at startup.",
        color=0xFFA500  # Orange
    )
    print("✅ Success!" if success else "❌ Failed!")
    print()
    
    print("All tests completed! Check your Discord channel.")


if __name__ == '__main__':
    main()
