#!/usr/bin/env python3
"""
Docker NVIDIA GPU Watchdog

Monitors a Docker container for GPU accessibility issues and restarts it when needed.
Sends Discord notifications when max restart limit is reached.
"""

import subprocess
import json
import time
import logging
import sys
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass
from typing import Optional
from urllib import request, error


@dataclass
class WatchdogConfig:
    """Configuration for the GPU watchdog."""
    container_name: str
    check_interval_seconds: int = 60
    max_restarts: int = 5
    discord_webhook_url: Optional[str] = None
    nvidia_smi_timeout: int = 10
    restart_cooldown_seconds: int = 30


class DiscordNotifier:
    """Handles Discord webhook notifications."""
    
    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url
    
    def send_alert(self, title: str, message: str, color: int = 0xFF0000) -> bool:
        """Send an alert to Discord via webhook."""
        if not self.webhook_url:
            return False
        
        embed = {
            "title": title,
            "description": message,
            "color": color,
            "timestamp": datetime.utcnow().isoformat(),
            "footer": {
                "text": "GPU Watchdog"
            }
        }
        
        payload = {
            "embeds": [embed]
        }
        
        try:
            req = request.Request(
                self.webhook_url,
                data=json.dumps(payload).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                    'User-Agent': 'GPU-Watchdog/1.0'
                },
                method='POST'
            )
            with request.urlopen(req, timeout=10) as response:
                return response.status == 204
        except Exception as e:
            logging.error(f"Failed to send Discord notification: {e}")
            return False


class DockerGPUWatchdog:
    """Watchdog that monitors Docker container GPU accessibility."""
    
    def __init__(self, config: WatchdogConfig):
        self.config = config
        self.restart_count = 0
        self.last_restart_time: Optional[float] = None
        self.discord = DiscordNotifier(config.discord_webhook_url) if config.discord_webhook_url else None
        self._setup_logging()
    
    def _setup_logging(self):
        """Configure logging."""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def _run_docker_command(self, cmd: list[str]) -> tuple[int, str, str]:
        """Run a docker command and return (returncode, stdout, stderr)."""
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "Command timed out"
        except Exception as e:
            return -1, "", str(e)
    
    def is_container_running(self) -> bool:
        """Check if the target container is running."""
        cmd = ['docker', 'inspect', '-f', '{{.State.Running}}', self.config.container_name]
        returncode, stdout, stderr = self._run_docker_command(cmd)
        
        if returncode != 0:
            self.logger.warning(f"Container {self.config.container_name} not found or not running")
            return False
        
        return stdout.strip().lower() == 'true'
    
    def check_gpu_accessible(self) -> bool:
        """Check if NVIDIA GPU is accessible inside the container."""
        cmd = [
            'docker', 'exec',
            self.config.container_name,
            'nvidia-smi'
        ]
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.config.nvidia_smi_timeout
            )
            
            if result.returncode == 0:
                return True
            
            # Check for known error patterns
            stderr_lower = result.stderr.lower()
            stdout_lower = result.stdout.lower()
            
            error_indicators = [
                'unknown error',
                'failed',
                'nvml error',
                'not found',
                'no such file',
                'couldn\'t',
                'unable',
                'error'
            ]
            
            for indicator in error_indicators:
                if indicator in stderr_lower or indicator in stdout_lower:
                    self.logger.warning(f"GPU error detected: {result.stderr or result.stdout}")
                    return False
            
            # Non-zero exit but no obvious error pattern - still treat as failure
            if result.returncode != 0:
                self.logger.warning(f"nvidia-smi exited with code {result.returncode}")
                return False
                
            return True
            
        except subprocess.TimeoutExpired:
            self.logger.error(f"nvidia-smi timed out after {self.config.nvidia_smi_timeout}s")
            return False
        except Exception as e:
            self.logger.error(f"Exception running nvidia-smi: {e}")
            return False
    
    def restart_container(self) -> bool:
        """Restart the Docker container."""
        self.logger.info(f"Restarting container: {self.config.container_name}")
        
        # Stop the container
        stop_cmd = ['docker', 'stop', self.config.container_name]
        returncode, _, stderr = self._run_docker_command(stop_cmd)
        
        if returncode != 0:
            self.logger.error(f"Failed to stop container: {stderr}")
        
        # Wait a moment for clean shutdown
        time.sleep(2)
        
        # Start the container
        start_cmd = ['docker', 'start', self.config.container_name]
        returncode, _, stderr = self._run_docker_command(start_cmd)
        
        if returncode != 0:
            self.logger.error(f"Failed to start container: {stderr}")
            return False
        
        # Wait for container to be ready
        time.sleep(5)
        
        # Verify container is running
        if not self.is_container_running():
            self.logger.error("Container failed to start")
            return False
        
        self.logger.info("Container restarted successfully")
        return True
    
    def send_failure_notification(self):
        """Send Discord notification when max restarts reached."""
        if not self.discord:
            return
        
        message = (
            f"Container: `{self.config.container_name}`\n"
            f"Failed after **{self.restart_count}** restart attempts.\n"
            f"GPU appears to be inaccessible and manual intervention is required.\n\n"
            f"The watchdog has stopped attempting restarts."
        )
        
        self.discord.send_alert(
            title="🚨 GPU Watchdog - Max Restarts Reached",
            message=message,
            color=0xFF0000  # Red
        )
        self.logger.info("Discord notification sent")
    
    def run(self):
        """Main watchdog loop."""
        self.logger.info(f"Starting GPU Watchdog for container: {self.config.container_name}")
        self.logger.info(f"Check interval: {self.config.check_interval_seconds}s")
        self.logger.info(f"Max restarts: {self.config.max_restarts}")
        self.logger.info(f"Discord notifications: {'Enabled' if self.discord else 'Disabled'}")
        
        # Initial check
        if not self.is_container_running():
            self.logger.error(f"Container {self.config.container_name} is not running!")
            if self.discord:
                self.discord.send_alert(
                    title="⚠️ GPU Watchdog - Container Not Running",
                    message=f"Container `{self.config.container_name}` is not running at startup.",
                    color=0xFFA500  # Orange
                )
            return
        
        consecutive_failures = 0
        
        while True:
            try:
                # Check if container is still running
                if not self.is_container_running():
                    self.logger.error("Container is no longer running!")
                    break
                
                # Check GPU accessibility
                if self.check_gpu_accessible():
                    if consecutive_failures > 0:
                        self.logger.info("GPU is accessible again - recovery confirmed, counters reset")
                        consecutive_failures = 0
                        self.restart_count = 0
                    else:
                        self.logger.debug("GPU check passed")
                else:
                    consecutive_failures += 1
                    self.logger.warning(f"GPU check failed (consecutive failures: {consecutive_failures})")
                    
                    # Check if we've exceeded max restarts
                    if self.restart_count >= self.config.max_restarts:
                        self.logger.error(f"Max restarts ({self.config.max_restarts}) reached. Giving up.")
                        self.send_failure_notification()
                        break
                    
                    # Attempt restart
                    self.logger.info(f"Attempting restart {self.restart_count + 1}/{self.config.max_restarts}")
                    
                    if self.restart_container():
                        self.restart_count += 1
                        self.last_restart_time = time.time()
                        
                        # Verify GPU is working after restart
                        time.sleep(2)
                        if self.check_gpu_accessible():
                            self.logger.info("GPU is accessible after restart - counters reset")
                            consecutive_failures = 0
                            self.restart_count = 0
                        else:
                            self.logger.warning("GPU still not accessible after restart")
                    else:
                        self.logger.error("Failed to restart container")
                
                # Wait before next check
                time.sleep(self.config.check_interval_seconds)
                
            except KeyboardInterrupt:
                self.logger.info("Watchdog stopped by user")
                break
            except Exception as e:
                self.logger.error(f"Unexpected error in watchdog loop: {e}")
                time.sleep(self.config.check_interval_seconds)


def load_config_from_env() -> WatchdogConfig:
    """Load configuration from environment variables."""
    import os
    
    container_name = os.getenv('WATCHDOG_CONTAINER_NAME')
    if not container_name:
        raise ValueError("WATCHDOG_CONTAINER_NAME environment variable is required")
    
    return WatchdogConfig(
        container_name=container_name,
        check_interval_seconds=int(os.getenv('WATCHDOG_CHECK_INTERVAL', '60')),
        max_restarts=int(os.getenv('WATCHDOG_MAX_RESTARTS', '5')),
        discord_webhook_url=os.getenv('WATCHDOG_DISCORD_WEBHOOK'),
        nvidia_smi_timeout=int(os.getenv('WATCHDOG_NVIDIA_SMI_TIMEOUT', '10')),
        restart_cooldown_seconds=int(os.getenv('WATCHDOG_RESTART_COOLDOWN', '30'))
    )


def main():
    """Entry point."""
    try:
        config = load_config_from_env()
    except ValueError as e:
        print(f"Configuration error: {e}")
        print("\nRequired environment variables:")
        print("  WATCHDOG_CONTAINER_NAME    - Name of the Docker container to monitor")
        print("\nOptional environment variables:")
        print("  WATCHDOG_CHECK_INTERVAL    - Seconds between checks (default: 60)")
        print("  WATCHDOG_MAX_RESTARTS      - Max restart attempts before giving up (default: 5)")
        print("  WATCHDOG_DISCORD_WEBHOOK   - Discord webhook URL for notifications")
        print("  WATCHDOG_NVIDIA_SMI_TIMEOUT - Timeout for nvidia-smi command (default: 10)")
        sys.exit(1)
    
    watchdog = DockerGPUWatchdog(config)
    watchdog.run()


if __name__ == '__main__':
    main()
