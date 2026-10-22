#!/usr/bin/env python3
import sys
import time
import rpapi
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

console = Console()

# VERSION = 'cu124-py311-v0.29.2'
# VERSION = 'cu128-py312-v0.32.0'
VERSION = '8.12.5'
TEMPLATE_ID = "jqw8e1my59"

NAME = 'ULTIMATE Stable Diffusion Kohya ComfyUI InvokeAI'
# NAME = 'FaceFusion Face Swapper and Enhancer'
# NAME = "A1111 Stable Diffusion 1.10.1 CUDA 12.4"
# NAME = 'ComfyUI RTX 5090 - Python 3.12'

IMAGE_NAME = f'ghcr.io/ashleykleynhans/stable-diffusion-webui:{VERSION}'
# IMAGE_NAME = f'ghcr.io/ashleykleynhans/comfyui:{VERSION}'
# IMAGE_NAME = 'ghcr.io/ashleykleynhans/comfyui:cu128-py312-v0.31.0'

GPU_TYPE_ID = "NVIDIA GeForce RTX 3090"
# GPU_TYPE_ID = 'NVIDIA GeForce RTX 5090'

ALLOWED_CUDA_VERSIONS = [
    "12.4",
    "12.5",
    "12.6",
    "12.7",
    "12.8",
    "12.9",
    "13.0",
    "13.1",
    "13.2",
    "13.3",
]
OS_DISK_SIZE_GB = 5
PERSISTENT_DISK_SIZE_GB = 80
CLOUD_TYPE = "COMMUNITY"
COUNTRY_CODE = "CA, FR"

RETRY_DELAY_SECONDS = 30

NAMED_PORTS = {
    'SSH': '22/tcp',
    'A1111 Stable Diffusion Web UI': '3000/http',
    'Kohya_ss GUI': '3010/http',
    'ComfyUI': '3020/http',
    'TensorBoard': '6006/http',
    'InvokeAI': '9090/http',
    'Code Server': '7777/http',
    'Application Manager': '8000/http',
    'Jupyter Lab': '8888/http',
    'Runpod File Uploader': '2999/http',
}

# NAMED_PORTS = {
#     "SSH": "22/tcp",
#     "ComfyUI": "3000/http",
#     # "Application Manager": "8000/http",
#     "Jupyter Lab": "8888/http",
#     "Runpod File Uploader": "2999/http",
#     "Code Server": "7777/http",
# }

PORTS = ",".join(NAMED_PORTS.values())


def _available_data_center_ids():
    """Return IDs of data centers matching the configured constraints.

    Checks the Runpod catalog for per-datacenter availability of
    GPU_TYPE_ID, scoped to the configured cloud type and minimum allowed
    CUDA version, and restricted to the configured country code(s).
    """
    min_cuda = ALLOWED_CUDA_VERSIONS[0] if ALLOWED_CUDA_VERSIONS else None
    response = runpod.get_gpu_availability(
        cloud=CLOUD_TYPE, count=1, min_cuda_version=min_cuda)
    if response.status_code != 200:
        console.print(
            f"[red]GPU availability check failed "
            f"(HTTP {response.status_code}), retrying[/red]"
        )
        return []

    countries = [c.strip()
                 for c in COUNTRY_CODE.split(",")] if COUNTRY_CODE else []
    data_center_ids = []
    for gpu in response.json().get("gpus", []):
        if gpu.get("id") != GPU_TYPE_ID:
            continue
        for dc in gpu.get("dataCenters", []):
            if dc.get("availability") == "NONE":
                continue
            data_center_id = dc.get("id", "")
            if countries and not any(c in data_center_id for c in countries):
                continue
            data_center_ids.append(data_center_id)
        break
    return data_center_ids


def create_on_demand_pod():
    data_center_ids = _available_data_center_ids()
    if not data_center_ids:
        console.print(
            f"[yellow]No {GPU_TYPE_ID} GPU available"
            f"{f' in {COUNTRY_CODE}' if COUNTRY_CODE else ''}, "
            f"retrying in {RETRY_DELAY_SECONDS} seconds[/yellow]"
        )
        time.sleep(RETRY_DELAY_SECONDS)
        return create_on_demand_pod()

    pod_config = {
        "name": NAME,
        "gpu": {
            "id": GPU_TYPE_ID,
            "count": 1,
            "allowedCudaVersions": ALLOWED_CUDA_VERSIONS,
        },
        "cloud": CLOUD_TYPE,
    }
    if TEMPLATE_ID:
        pod_config["templateId"] = TEMPLATE_ID
    else:
        pod_config.update({
            "image": IMAGE_NAME,
            "disk": OS_DISK_SIZE_GB,
            "ports": PORTS.split(","),
            "mounts": {
                "persistent": {
                    "size": PERSISTENT_DISK_SIZE_GB,
                    "path": "/workspace",
                }
            },
        })
    if COUNTRY_CODE:
        pod_config["dataCenterIds"] = data_center_ids

    response = runpod.create_pod(pod_config)
    resp_json = response.json()
    if response.status_code in (200, 201) and "pod" in resp_json:
        return _display_success(resp_json["pod"])

    detail = resp_json.get("detail", "")
    if response.status_code == 400 and (
        "does not have the resources" in detail
        or "no longer any instances available" in detail
        or "enough disk space" in detail
    ):
        console.print(
            "[yellow]Resources unavailable, retrying in 5 seconds[/yellow]"
        )
        time.sleep(5)
        return create_on_demand_pod()

    console.print(f"[red]{response.status_code}[/red]")
    console.print_json(data=resp_json)


def _display_success(pod):
    console.print()
    table = Table(show_header=False, box=box.SIMPLE, padding=(0, 1))
    table.add_column("Key", style="bold cyan")
    table.add_column("Value")
    table.add_row("Pod ID", pod.get("id", ""))
    table.add_row("Name", pod.get("name", ""))
    table.add_row("Status", pod.get("status", ""))
    table.add_row("Image", pod.get("image", ""))
    gpu_info = pod.get("gpu", {})
    table.add_row(
        "GPU", f"{gpu_info.get('id', '')} x {gpu_info.get('count', '')}")
    ports = pod.get("ports", [])
    if isinstance(ports, str):
        ports = ports.split(",")
    table.add_row("Ports", ", ".join(ports))
    table.add_row("Cloud", pod.get("cloud", ""))
    if pod.get("dataCenterId"):
        table.add_row("Data Center", pod["dataCenterId"])
    if pod.get("cost"):
        table.add_row("Cost/hr", f"${pod['cost']}")
    console.print(Panel(table, title="[bold green]Pod Created[/bold green]"))
    sys.exit()


if __name__ == "__main__":
    runpod = rpapi.API()
    create_on_demand_pod()
