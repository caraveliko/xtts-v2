# -*- coding: utf-8 -*-
"""
Coqui XTTS v2 Studio Pro — System Monitor Module
Telemetría en tiempo real de CPU, RAM, GPU (Nvidia RTX 4060 Ti 16GB) y estimación de TOPS de IA.
"""

import time
import psutil
import subprocess
from typing import Dict, Any
from src import logger

# --- VARIABLES DE CACHÉ DE TELEMETRÍA ---
_CACHE_TIMEOUT_SEC = 1.5
_last_check_time = 0.0
_cached_stats: Dict[str, Any] = {}

def obtener_stats_dict() -> Dict[str, Any]:
    """Obtiene y calcula telemetría detallada del hardware del sistema (con caché de 1.5s)."""
    global _last_check_time, _cached_stats
    now = time.time()
    
    if now - _last_check_time < _CACHE_TIMEOUT_SEC and _cached_stats:
        return _cached_stats

    # 1. Obtener métricas CPU y RAM
    cpu_usage = psutil.cpu_percent()
    ram_usage = psutil.virtual_memory().percent
    
    # 2. Temperatura de CPU
    cpu_temp = "N/A"
    cpu_temp_val = 0.0
    try:
        temps = psutil.sensors_temperatures()
        for key in ['k10temp', 'coretemp', 'cpu_thermal', 'acpitz']:
            if key in temps and temps[key]:
                cpu_temp_val = temps[key][0].current
                cpu_temp = f"{round(cpu_temp_val, 1)}°C"
                break
        if cpu_temp == "N/A":
            for name, entries in temps.items():
                if entries:
                    cpu_temp_val = entries[0].current
                    cpu_temp = f"{round(cpu_temp_val, 1)}°C"
                    break
    except Exception:
        pass

    # 3. Telemetría de GPU NVIDIA vía nvidia-smi
    vram_used = 0
    vram_total = 16384  # RTX 4060 Ti 16GB por defecto
    gpu_temp = "N/A"
    gpu_temp_val = 0.0
    try:
        res = subprocess.check_output([
            "nvidia-smi", "--query-gpu=memory.used,memory.total,temperature.gpu", 
            "--format=csv,nounits,noheader"
        ]).decode("utf-8").strip().split(",")
        vram_used = int(res[0].strip())
        vram_total = int(res[1].strip())
        gpu_temp_val = float(res[2].strip())
        gpu_temp = f"{gpu_temp_val}°C"
    except Exception:
        pass
        
    vram_percent = round((vram_used / vram_total) * 100, 1) if vram_total > 0 else 0.0
    
    # Estimación de TOPS de IA (La RTX 4060 Ti ofrece hasta 353 Tensor TOPS en FP16/FP8)
    tops = round(float(vram_percent / 100.0) * 353.0 + float(cpu_usage / 100.0) * 5.0, 1)
    if tops < 0.5:
        tops = 0.8
    tops_percent = min(100.0, round((tops / 353.0) * 100, 1))

    _cached_stats = {
        "cpu_usage": cpu_usage,
        "cpu_temp": cpu_temp,
        "cpu_temp_val": cpu_temp_val,
        "ram_usage": ram_usage,
        "vram_used": vram_used,
        "vram_total": vram_total,
        "vram_percent": vram_percent,
        "gpu_temp": gpu_temp,
        "gpu_temp_val": gpu_temp_val,
        "tops": tops,
        "tops_percent": tops_percent
    }
    _last_check_time = now
    return _cached_stats

def obtener_stats_html() -> str:
    """Genera la plantilla HTML renderizada del monitor para el DAW Dashboard."""
    try:
        stats = obtener_stats_dict()
        
        # Color de temperatura de CPU
        cpu_val = stats["cpu_temp_val"]
        if cpu_val > 75:
            cpu_color = "#f43f5e"
        elif cpu_val > 55:
            cpu_color = "#f97316"
        elif cpu_val > 0:
            cpu_color = "#06b6d4"
        else:
            cpu_color = "#94a3b8"

        # Color de temperatura de GPU
        gpu_val = stats["gpu_temp_val"]
        if gpu_val > 75:
            gpu_color = "#f43f5e"
        elif gpu_val > 55:
            gpu_color = "#f97316"
        elif gpu_val > 0:
            gpu_color = "#06b6d4"
        else:
            gpu_color = "#94a3b8"

        html = f"""
        <div class="system-monitor-container" style="display: flex; gap: 20px; justify-content: space-between; background: rgba(10, 15, 30, 0.45); backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px); border-radius: 16px; border: 1px solid rgba(124, 58, 237, 0.2); padding: 16px 24px; margin-bottom: 20px; box-shadow: 0 12px 40px 0 rgba(0, 0, 0, 0.65), 0 0 20px rgba(124, 58, 237, 0.05); font-family: 'Outfit', sans-serif;">
            <!-- CPU -->
            <div style="flex: 1; text-align: left; border-right: 1px solid rgba(124, 58, 237, 0.15); padding-right: 15px;">
                <span style="font-size: 11px; color: #a78bfa; text-transform: uppercase; letter-spacing: 1.5px; font-weight: 800; display: block; margin-bottom: 4px; text-shadow: 0 0 10px rgba(167, 139, 250, 0.15);">🧠 CPU CENTRAL</span>
                <div style="font-size: 22px; color: #ffffff; font-weight: 800; margin: 4px 0; text-shadow: 0 0 12px rgba(255, 255, 255, 0.2); display: flex; justify-content: space-between; align-items: center; gap: 8px;">
                    <span>{stats["cpu_usage"]}%</span>
                    <span style="font-size: 11.5px; background: rgba(4, 6, 14, 0.6); padding: 3px 8px; border-radius: 8px; color: {cpu_color}; border: 1px solid rgba(124, 58, 237, 0.2); font-weight: 800; box-shadow: 0 0 8px {cpu_color}33;">🔥 {stats["cpu_temp"]}</span>
                </div>
                <div style="background: rgba(4, 6, 14, 0.5); border-radius: 10px; height: 6px; overflow: hidden; width: 100%; border: 1px solid rgba(255, 255, 255, 0.05);">
                    <div style="background: linear-gradient(90deg, #06b6d4, #7c3aed); height: 100%; width: {stats["cpu_usage"]}%; border-radius: 10px; transition: width 0.4s ease-out; box-shadow: 0 0 8px rgba(6, 182, 212, 0.5);"></div>
                </div>
            </div>
            <!-- RAM -->
            <div style="flex: 1; text-align: left; border-right: 1px solid rgba(124, 58, 237, 0.15); padding-right: 15px; padding-left: 5px;">
                <span style="font-size: 11px; color: #a78bfa; text-transform: uppercase; letter-spacing: 1.5px; font-weight: 800; display: block; margin-bottom: 4px; text-shadow: 0 0 10px rgba(167, 139, 250, 0.15);">💾 RAM DE PISTAS</span>
                <div style="font-size: 22px; color: #ffffff; font-weight: 800; margin: 4px 0; text-shadow: 0 0 12px rgba(255, 255, 255, 0.2);">{stats["ram_usage"]}%</div>
                <div style="background: rgba(4, 6, 14, 0.5); border-radius: 10px; height: 6px; overflow: hidden; width: 100%; border: 1px solid rgba(255, 255, 255, 0.05);">
                    <div style="background: linear-gradient(90deg, #7c3aed, #ec4899); height: 100%; width: {stats["ram_usage"]}%; border-radius: 10px; transition: width 0.4s ease-out; box-shadow: 0 0 8px rgba(124, 58, 237, 0.5);"></div>
                </div>
            </div>
            <!-- VRAM (RTX 4060 Ti) -->
            <div style="flex: 1.3; text-align: left; border-right: 1px solid rgba(124, 58, 237, 0.15); padding-right: 15px; padding-left: 5px;">
                <span style="font-size: 11px; color: #a78bfa; text-transform: uppercase; letter-spacing: 1.5px; font-weight: 800; display: block; margin-bottom: 4px; text-shadow: 0 0 10px rgba(167, 139, 250, 0.15);">⚡ GPU VRAM (RTX 4060 Ti)</span>
                <div style="font-size: 17px; color: #ffffff; font-weight: 800; margin: 6px 0; text-shadow: 0 0 12px rgba(255, 255, 255, 0.2); display: flex; justify-content: space-between; align-items: center; gap: 8px;">
                    <span>{stats["vram_used"]} / {stats["vram_total"]} MB ({stats["vram_percent"]}%)</span>
                    <span style="font-size: 11.5px; background: rgba(4, 6, 14, 0.6); padding: 3px 8px; border-radius: 8px; color: {gpu_color}; border: 1px solid rgba(124, 58, 237, 0.2); font-weight: 800; box-shadow: 0 0 8px {gpu_color}33;">🔥 {stats["gpu_temp"]}</span>
                </div>
                <div style="background: rgba(4, 6, 14, 0.5); border-radius: 10px; height: 6px; overflow: hidden; width: 100%; border: 1px solid rgba(255, 255, 255, 0.05);">
                    <div style="background: linear-gradient(90deg, #06b6d4, #4f46e5); height: 100%; width: {stats["vram_percent"]}%; border-radius: 10px; transition: width 0.4s ease-out; box-shadow: 0 0 8px rgba(6, 182, 212, 0.4);"></div>
                </div>
            </div>
            <!-- IA CORE Performance -->
            <div style="flex: 1.2; text-align: left; padding-left: 5px;">
                <span style="font-size: 11px; color: #a78bfa; text-transform: uppercase; letter-spacing: 1.5px; font-weight: 800; display: block; margin-bottom: 4px; text-shadow: 0 0 10px rgba(167, 139, 250, 0.15);">🧬 IA CORE (Max 353 TOPS)</span>
                <div style="font-size: 22px; color: #22d3ee; font-weight: 900; margin: 4px 0; text-shadow: 0 0 14px rgba(34, 211, 238, 0.65);">{stats["tops"]} TOPS</div>
                <div style="background: rgba(4, 6, 14, 0.5); border-radius: 10px; height: 6px; overflow: hidden; width: 100%; border: 1px solid rgba(255, 255, 255, 0.05);">
                    <div style="background: linear-gradient(90deg, #6366f1, #22d3ee); height: 100%; width: {stats["tops_percent"]}%; border-radius: 10px; transition: width 0.4s ease-out; box-shadow: 0 0 10px rgba(34, 211, 238, 0.5);"></div>
                </div>
            </div>
        </div>
        """
        return html
    except Exception as e:
        logger.error(f"Error generando stats HTML: {e}")
        return f"<div style='color:#f43f5e; font-weight:bold; padding: 15px; background:rgba(244,63,94,0.1); border: 1px solid rgba(244,63,94,0.3); border-radius: 10px;'>⚠️ Error de monitor: {e}</div>"
