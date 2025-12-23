# GPU Ollama Setup Script for Windows
# This script manages a GPU-enabled Ollama container outside of Kubernetes
# because Docker Desktop Kubernetes doesn't support NVIDIA GPU passthrough.
#
# Prerequisites:
# - NVIDIA GPU with drivers installed
# - Docker Desktop with WSL2 backend
# - NVIDIA Container Toolkit configured

param(
    [Parameter(Position=0)]
    [ValidateSet("start", "stop", "status", "logs", "pull-model", "restart", "setup")]
    [string]$Action = "status",

    [string]$Model = "qwen2.5-coder:7b",
    [int]$Port = 11435,
    [string]$ContainerName = "ollama-gpu",
    [string]$VolumeName = "ollama-gpu-data"
)

$ErrorActionPreference = "Stop"

function Write-Status {
    param([string]$Message, [string]$Type = "INFO")
    $color = switch ($Type) {
        "INFO"    { "Cyan" }
        "SUCCESS" { "Green" }
        "WARNING" { "Yellow" }
        "ERROR"   { "Red" }
        default   { "White" }
    }
    Write-Host "[$Type] $Message" -ForegroundColor $color
}

function Test-NvidiaGpu {
    Write-Status "Checking NVIDIA GPU availability..."
    try {
        $result = docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Status "NVIDIA GPU is available" "SUCCESS"
            return $true
        }
    } catch {
        Write-Status "NVIDIA GPU check failed: $_" "ERROR"
    }
    return $false
}

function Get-ContainerStatus {
    $container = docker ps -a --filter "name=^${ContainerName}$" --format "{{.Status}}" 2>$null
    if ($container) {
        if ($container -like "Up*") {
            return "running"
        } else {
            return "stopped"
        }
    }
    return "not_found"
}

function Start-OllamaGpu {
    $status = Get-ContainerStatus

    if ($status -eq "running") {
        Write-Status "Ollama GPU container is already running" "WARNING"
        return
    }

    if (-not (Test-NvidiaGpu)) {
        Write-Status "NVIDIA GPU is not available. Cannot start GPU Ollama." "ERROR"
        exit 1
    }

    if ($status -eq "stopped") {
        Write-Status "Starting existing Ollama GPU container..."
        docker start $ContainerName
    } else {
        Write-Status "Creating new Ollama GPU container..."
        docker run -d `
            --gpus all `
            --name $ContainerName `
            -p "${Port}:11434" `
            -v "${VolumeName}:/root/.ollama" `
            --restart unless-stopped `
            ollama/ollama
    }

    Write-Status "Waiting for Ollama to be ready..."
    $maxAttempts = 30
    $attempt = 0
    while ($attempt -lt $maxAttempts) {
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$Port/api/tags" -TimeoutSec 2 -ErrorAction SilentlyContinue
            if ($response.StatusCode -eq 200) {
                Write-Status "Ollama GPU is ready on port $Port" "SUCCESS"
                return
            }
        } catch {
            # Ignore errors during startup
        }
        $attempt++
        Start-Sleep -Seconds 1
    }

    Write-Status "Ollama took too long to start. Check logs with: .\setup-gpu-ollama.ps1 logs" "WARNING"
}

function Stop-OllamaGpu {
    $status = Get-ContainerStatus

    if ($status -eq "not_found") {
        Write-Status "Ollama GPU container not found" "WARNING"
        return
    }

    if ($status -eq "stopped") {
        Write-Status "Ollama GPU container is already stopped" "WARNING"
        return
    }

    Write-Status "Stopping Ollama GPU container..."
    docker stop $ContainerName
    Write-Status "Ollama GPU container stopped" "SUCCESS"
}

function Show-Status {
    $status = Get-ContainerStatus

    Write-Host ""
    Write-Host "=== Ollama GPU Status ===" -ForegroundColor Cyan
    Write-Host ""

    switch ($status) {
        "running" {
            Write-Status "Container: Running" "SUCCESS"

            # Get container details
            $info = docker inspect $ContainerName 2>$null | ConvertFrom-Json
            if ($info) {
                $created = $info[0].Created
                $ports = $info[0].NetworkSettings.Ports
                Write-Host "  Created: $created"
                Write-Host "  Port: $Port -> 11434"
            }

            # Check loaded models
            try {
                $response = Invoke-WebRequest -Uri "http://localhost:$Port/api/tags" -TimeoutSec 5
                $models = ($response.Content | ConvertFrom-Json).models
                Write-Host ""
                Write-Host "  Loaded Models:" -ForegroundColor Cyan
                if ($models -and $models.Count -gt 0) {
                    foreach ($m in $models) {
                        $size = [math]::Round($m.size / 1GB, 2)
                        Write-Host "    - $($m.name) (${size} GB)"
                    }
                } else {
                    Write-Host "    No models loaded. Run: .\setup-gpu-ollama.ps1 pull-model"
                }
            } catch {
                Write-Status "Could not query Ollama API" "WARNING"
            }
        }
        "stopped" {
            Write-Status "Container: Stopped" "WARNING"
            Write-Host "  Run: .\setup-gpu-ollama.ps1 start"
        }
        "not_found" {
            Write-Status "Container: Not Found" "WARNING"
            Write-Host "  Run: .\setup-gpu-ollama.ps1 setup"
        }
    }

    Write-Host ""
}

function Show-Logs {
    $status = Get-ContainerStatus

    if ($status -eq "not_found") {
        Write-Status "Ollama GPU container not found" "ERROR"
        exit 1
    }

    docker logs -f $ContainerName
}

function Pull-Model {
    $status = Get-ContainerStatus

    if ($status -ne "running") {
        Write-Status "Ollama GPU container is not running. Starting it first..." "WARNING"
        Start-OllamaGpu
    }

    Write-Status "Pulling model: $Model"
    docker exec $ContainerName ollama pull $Model

    if ($LASTEXITCODE -eq 0) {
        Write-Status "Model $Model pulled successfully" "SUCCESS"
    } else {
        Write-Status "Failed to pull model $Model" "ERROR"
        exit 1
    }
}

function Restart-OllamaGpu {
    Stop-OllamaGpu
    Start-Sleep -Seconds 2
    Start-OllamaGpu
}

function Setup-OllamaGpu {
    Write-Host ""
    Write-Host "=== GPU Ollama Setup ===" -ForegroundColor Cyan
    Write-Host ""

    # Check prerequisites
    if (-not (Test-NvidiaGpu)) {
        Write-Status "NVIDIA GPU is not available." "ERROR"
        Write-Host ""
        Write-Host "Please ensure:" -ForegroundColor Yellow
        Write-Host "  1. NVIDIA GPU drivers are installed"
        Write-Host "  2. Docker Desktop is using WSL2 backend"
        Write-Host "  3. NVIDIA Container Toolkit is configured"
        Write-Host ""
        Write-Host "Test with: docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi"
        exit 1
    }

    # Start container
    Start-OllamaGpu

    # Pull model
    Pull-Model

    Write-Host ""
    Write-Status "GPU Ollama setup complete!" "SUCCESS"
    Write-Host ""
    Write-Host "Ollama is running on: http://localhost:$Port" -ForegroundColor Green
    Write-Host ""
    Write-Host "For Kubernetes services to connect, use: http://host.docker.internal:$Port" -ForegroundColor Cyan
    Write-Host ""
}

# Main execution
switch ($Action) {
    "start"      { Start-OllamaGpu }
    "stop"       { Stop-OllamaGpu }
    "status"     { Show-Status }
    "logs"       { Show-Logs }
    "pull-model" { Pull-Model }
    "restart"    { Restart-OllamaGpu }
    "setup"      { Setup-OllamaGpu }
}
