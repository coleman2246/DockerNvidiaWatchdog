#!/usr/bin/env python3
"""
Dry run script for GPU Watchdog.

Runs a single GPU check on the configured container and reports the result.
Does not restart the container - just reports whether the GPU is accessible.
"""

import subprocess
import sys
from pathlib import Path


def load_env():
    """Load environment variables from .env file."""
    env_file = Path(__file__).parent / ".env"
    
    if not env_file.exists():
        print("❌ Error: .env file not found!")
        print("   Please copy .env.example to .env and configure it:")
        print("     cp .env.example .env")
        print("     nano .env")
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


def check_container_running(container_name: str) -> bool:
    """Check if the container is running."""
    try:
        result = subprocess.run(
            ['docker', 'inspect', '-f', '{{.State.Running}}', container_name],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.returncode == 0 and result.stdout.strip().lower() == 'true'
    except Exception:
        return False


def check_gpu_accessible(container_name: str, timeout: int = 10) -> tuple[bool, str]:
    """
    Check if NVIDIA GPU is accessible inside the container.
    Returns (is_accessible, message)
    """
    try:
        result = subprocess.run(
            ['docker', 'exec', container_name, 'nvidia-smi'],
            capture_output=True,
            text=True,
            timeout=timeout
        )
        
        if result.returncode == 0:
            # Parse GPU info from output
            lines = result.stdout.strip().split('\n')
            gpu_info = None
            for line in lines:
                if 'NVIDIA' in line or 'GeForce' in line or 'RTX' in line or 'GTX' in line or 'Tesla' in line:
                    gpu_info = line.strip()
                    break
            
            if gpu_info:
                return True, f"GPU detected: {gpu_info[:80]}"
            return True, "GPU accessible (nvidia-smi returned successfully)"
        
        # Check for known error patterns
        stderr_lower = result.stderr.lower() if result.stderr else ""
        stdout_lower = result.stdout.lower() if result.stdout else ""
        combined = stderr_lower + stdout_lower
        
        error_indicators = [
            ('unknown error', 'GPU returned an unknown error (driver issue likely)'),
            ('nvml error', 'NVML library error detected'),
            ('not found', 'nvidia-smi not found in container'),
            ('no such file', 'NVIDIA drivers not accessible'),
            ('couldn\'t', 'Failed to communicate with NVIDIA driver'),
            ('unable', 'Unable to access GPU'),
            ('permission denied', 'Permission denied accessing GPU'),
            ('failed', 'GPU check failed'),
        ]
        
        for indicator, msg in error_indicators:
            if indicator in combined:
                return False, msg
        
        # Generic failure
        if result.stderr:
            return False, f"Error: {result.stderr[:100]}"
        return False, f"nvidia-smi exited with code {result.returncode}"
        
    except subprocess.TimeoutExpired:
        return False, f"nvidia-smi timed out after {timeout}s"
    except FileNotFoundError:
        return False, "Docker command not found - is Docker installed?"
    except Exception as e:
        return False, f"Exception: {e}"


def main():
    load_env()
    import os
    
    container_name = os.getenv('WATCHDOG_CONTAINER_NAME')
    timeout = int(os.getenv('WATCHDOG_NVIDIA_SMI_TIMEOUT', '10'))
    
    if not container_name:
        print("❌ Error: WATCHDOG_CONTAINER_NAME not set in .env")
        sys.exit(1)
    
    print(f"🔍 GPU Watchdog - Dry Run")
    print(f"   Container: {container_name}")
    print(f"   Timeout: {timeout}s")
    print()
    
    # Check if container is running
    print("1. Checking if container is running...")
    if not check_container_running(container_name):
        print(f"   ❌ Container '{container_name}' is not running!")
        print()
        print("Result: FAILED - Container must be running to check GPU")
        sys.exit(1)
    print(f"   ✅ Container is running")
    print()
    
    # Check GPU accessibility
    print("2. Running nvidia-smi inside container...")
    is_accessible, message = check_gpu_accessible(container_name, timeout)
    
    if is_accessible:
        print(f"   ✅ {message}")
        print()
        print("Result: SUCCESS - GPU is accessible")
        sys.exit(0)
    else:
        print(f"   ❌ {message}")
        print()
        print("Result: FAILED - GPU is NOT accessible")
        print()
        print("The watchdog would restart the container at this point.")
        sys.exit(1)


if __name__ == '__main__':
    main()
