#!/bin/bash
# Deploy script for Docker NVIDIA GPU Watchdog
# Run this on the target server after SCPing the folder

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/opt/gpu-watchdog"
SERVICE_NAME="gpu-watchdog"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

check_root() {
    if [[ $EUID -ne 0 ]]; then
        log_error "This script must be run as root (use sudo)"
        exit 1
    fi
}

check_docker() {
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed or not in PATH"
        exit 1
    fi
    
    if ! docker info &> /dev/null; then
        log_error "Docker daemon is not running or user lacks permissions"
        exit 1
    fi
    
    log_success "Docker is available"
}

check_python() {
    if ! command -v python3 &> /dev/null; then
        log_error "Python 3 is not installed"
        exit 1
    fi
    
    PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
    log_success "Python version: $PYTHON_VERSION"
}

validate_env() {
    local env_file="$SCRIPT_DIR/.env"
    
    if [ ! -f "$env_file" ]; then
        log_error ".env file not found!"
        log_info "Please create .env from the example:"
        log_info "  cp .env.example .env"
        log_info "  nano .env"
        exit 1
    fi
    
    # Source the env file to check required vars
    set -a
    source "$env_file"
    set +a
    
    if [ -z "$WATCHDOG_CONTAINER_NAME" ]; then
        log_error "WATCHDOG_CONTAINER_NAME is not set in .env"
        exit 1
    fi
    
    log_success "Environment file validated"
    log_info "Container to monitor: $WATCHDOG_CONTAINER_NAME"
    
    # Check if container exists
    if ! docker ps -a --format '{{.Names}}' | grep -q "^${WATCHDOG_CONTAINER_NAME}$"; then
        log_warning "Container '$WATCHDOG_CONTAINER_NAME' not found!"
        log_warning "Make sure the container name is correct and the container exists."
        read -p "Continue anyway? (y/N): " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            exit 1
        fi
    else
        log_success "Container '$WATCHDOG_CONTAINER_NAME' found"
    fi
}

install_files() {
    log_info "Installing to $INSTALL_DIR..."
    
    # Create install directory
    mkdir -p "$INSTALL_DIR"
    
    # Copy files
    cp "$SCRIPT_DIR/gpu_watchdog.py" "$INSTALL_DIR/"
    cp "$SCRIPT_DIR/.env" "$INSTALL_DIR/"
    cp "$SCRIPT_DIR/run.sh" "$INSTALL_DIR/"
    
    # Set permissions
    chmod +x "$INSTALL_DIR/run.sh"
    chmod 600 "$INSTALL_DIR/.env"  # Secure the env file
    
    log_success "Files installed to $INSTALL_DIR"
}

install_systemd_service() {
    log_info "Installing systemd service..."
    
    # Copy service file
    cp "$SCRIPT_DIR/gpu-watchdog.service" "/etc/systemd/system/${SERVICE_NAME}.service"
    
    # Reload systemd
    systemctl daemon-reload
    
    log_success "Systemd service installed"
}

start_service() {
    log_info "Starting gpu-watchdog service..."
    
    # Enable service to start on boot
    systemctl enable "$SERVICE_NAME"
    
    # Start the service
    systemctl start "$SERVICE_NAME"
    
    # Wait a moment and check status
    sleep 2
    
    if systemctl is-active --quiet "$SERVICE_NAME"; then
        log_success "Service is running!"
    else
        log_error "Service failed to start"
        log_info "Check logs with: journalctl -u $SERVICE_NAME -n 50"
        exit 1
    fi
}

show_status() {
    echo
    echo "========================================"
    log_success "Deployment complete!"
    echo "========================================"
    echo
    log_info "Useful commands:"
    echo "  View status:     sudo systemctl status $SERVICE_NAME"
    echo "  View logs:       sudo journalctl -u $SERVICE_NAME -f"
    echo "  Restart service: sudo systemctl restart $SERVICE_NAME"
    echo "  Stop service:    sudo systemctl stop $SERVICE_NAME"
    echo "  Edit config:     sudo nano $INSTALL_DIR/.env"
    echo
    log_info "Configuration file: $INSTALL_DIR/.env"
    log_info "To update config, edit the .env file and restart the service"
    echo
}

uninstall() {
    log_warning "This will uninstall the GPU watchdog service"
    read -p "Are you sure? (y/N): " -n 1 -r
    echo
    
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        log_info "Uninstall cancelled"
        exit 0
    fi
    
    log_info "Stopping and disabling service..."
    systemctl stop "$SERVICE_NAME" 2>/dev/null || true
    systemctl disable "$SERVICE_NAME" 2>/dev/null || true
    
    log_info "Removing service file..."
    rm -f "/etc/systemd/system/${SERVICE_NAME}.service"
    systemctl daemon-reload
    
    log_info "Removing installation directory..."
    rm -rf "$INSTALL_DIR"
    
    log_success "Uninstall complete"
}

# Main
case "${1:-install}" in
    install)
        check_root
        check_docker
        check_python
        validate_env
        install_files
        install_systemd_service
        start_service
        show_status
        ;;
    uninstall)
        check_root
        uninstall
        ;;
    status)
        systemctl status "$SERVICE_NAME"
        ;;
    logs)
        journalctl -u "$SERVICE_NAME" -f
        ;;
    *)
        echo "Usage: $0 {install|uninstall|status|logs}"
        echo
        echo "Commands:"
        echo "  install   - Install and start the watchdog service (default)"
        echo "  uninstall - Remove the watchdog service"
        echo "  status    - Check service status"
        echo "  logs      - Follow service logs"
        exit 1
        ;;
esac
