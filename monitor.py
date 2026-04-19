"""
monitor.py — System Monitor
Reads real-time data: CPU, RAM, temperature, running processes, active window.
Uses psutil (cross-platform) + platform-specific active window detection.
"""

import psutil
import time
import platform
import subprocess
import re
import shutil
from collections import deque

from window_activity import scan_window_activity


def safe_process_iter(attrs):
    try:
        iterator = psutil.process_iter(attrs)
    except (psutil.Error, PermissionError, OSError):
        return []

    while True:
        try:
            yield next(iterator)
        except StopIteration:
            return
        except (psutil.Error, PermissionError, OSError):
            return


def get_active_apps(limit=15):
    monitor = SystemMonitor()
    snapshot = monitor.snapshot()
    apps = []
    seen = set()

    for proc in snapshot.get("top_procs", [])[:limit]:
        name = str(proc.get("name", "")).strip().lower()
        if not name or name in seen:
            continue
        seen.add(name)
        apps.append(name)

    active_window = str(snapshot.get("active_window", "")).strip()
    if active_window and active_window.lower() not in {"unknown", ""}:
        apps.append(active_window)

    for item in snapshot.get("window_activity", {}).get("detected", []):
        label = str(item.get("label", "")).strip().lower()
        if label and label not in seen:
            seen.add(label)
            apps.append(label)

    return apps

class SystemMonitor:
    def __init__(self):
        self.platform = platform.system()  # 'Linux', 'Windows', 'Darwin'
        self.history = deque(maxlen=20)
        self._proc_cpu_init()

    def _proc_cpu_init(self):
        """
        psutil cpu_percent needs a first call with interval=None to initialize.
        We prime it here so first real snapshot has valid values.
        """
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            return

        for p in safe_process_iter(['pid', 'name', 'cpu_percent']):
            try:
                p.cpu_percent(interval=None)
            except Exception:
                pass
        time.sleep(0.5)

    def snapshot(self):
        """
        Collect a full system snapshot and return as a dict.
        This is the single source of truth passed to IntentDetector and Scheduler.
        """
        snapshot = {
            'cpu_total'    : self._cpu_total(),
            'cpu_per_core' : self._cpu_per_core(),
            'gpu_percent'  : self._gpu_percent(),
            'ram_percent'  : self._ram_percent(),
            'ram_available_mb': self._ram_available_mb(),
            'cpu_temp'     : self._cpu_temp(),
            'top_procs'    : self._top_processes(n=15),
            'all_procs'    : self._all_processes(),
            'active_window': self._active_window(),
            'platform'     : self.platform,
            'timestamp'    : time.time(),
        }
        snapshot['window_activity'] = scan_window_activity(snapshot['active_window'])
        self._record_history(snapshot)
        snapshot['history'] = list(self.history)
        return snapshot

    def _record_history(self, snapshot):
        self.history.append(
            {
                'timestamp': round(snapshot.get('timestamp', time.time()), 2),
                'cpu_total': round(snapshot.get('cpu_total', 0.0), 1),
                'ram_percent': round(snapshot.get('ram_percent', 0.0), 1),
                'gpu_percent': round(snapshot.get('gpu_percent', 0.0), 1),
                'cpu_temp': snapshot.get('cpu_temp', 'N/A'),
            }
        )

    def _cpu_total(self):
        try:
            return psutil.cpu_percent(interval=0.3)
        except Exception:
            return 0.0

    def _cpu_per_core(self):
        try:
            return psutil.cpu_percent(interval=0.1, percpu=True)
        except Exception:
            return []

    def _ram_percent(self):
        try:
            return psutil.virtual_memory().percent
        except Exception:
            return 0.0

    def _ram_available_mb(self):
        try:
            return psutil.virtual_memory().available / (1024 * 1024)
        except Exception:
            return 0.0

    def _gpu_percent(self):
        if self.platform == 'Darwin':
            return self._gpu_percent_macos()
        elif self.platform == 'Windows':
            return self._gpu_percent_windows()
        elif self.platform == 'Linux':
            return self._gpu_percent_linux()
        return 0.0

    def _gpu_percent_windows(self):
        """Try nvidia-smi on Windows."""
        return self._gpu_percent_nvidia()

    def _gpu_percent_linux(self):
        """Try nvidia-smi or sysfs (AMD) on Linux."""
        val = self._gpu_percent_nvidia()
        if val > 0:
            return val
        
        # Try AMD sysfs fallback
        try:
            path = "/sys/class/drm/card0/device/gpu_busy_percent"
            if os.path.exists(path):
                with open(path, "r") as f:
                    return float(f.read().strip())
        except Exception:
            pass
        return 0.0

    def _gpu_percent_nvidia(self):
        """Generic nvidia-smi runner."""
        if shutil.which('nvidia-smi') is None:
            return 0.0
        try:
            # Query GPU usage in CSV format
            result = subprocess.run(
                ['nvidia-smi', '--query-gpu=utilization.gpu', '--format=csv,noheader,nounits'],
                capture_output=True,
                text=True,
                timeout=4,
                check=False
            )
            if result.returncode == 0 and result.stdout.strip():
                vals = [float(x.strip()) for x in result.stdout.strip().split('\n') if x.strip()]
                return max(vals) if vals else 0.0
        except Exception:
            pass
        return 0.0

    def _gpu_percent_macos(self):
        try:
            result = subprocess.run(
                ['ioreg', '-r', '-d', '1', '-w', '0', '-c', 'IOAccelerator'],
                capture_output=True,
                text=True,
                check=True,
                timeout=4,
            )
        except Exception:
            return 0.0

        patterns = (
            r'"Device Utilization %"\s*=\s*(\d+)',
            r'"Renderer Utilization %"\s*=\s*(\d+)',
            r'"Tiler Utilization %"\s*=\s*(\d+)',
        )
        values = []
        for pattern in patterns:
            match = re.search(pattern, result.stdout)
            if match:
                try:
                    values.append(float(match.group(1)))
                except (TypeError, ValueError):
                    pass
        if not values:
            return 0.0
        return max(values)

    def _cpu_temp(self):
        """
        Try to read CPU temperature.
        Returns float °C, or 'N/A' if not available (common on some Linux VMs, macOS).
        """
        if self.platform == 'Darwin':
            temp = self._cpu_temp_macos()
            if temp != 'N/A':
                return temp
        elif self.platform == 'Windows':
            temp = self._cpu_temp_windows()
            if temp != 'N/A':
                return temp

        try:
            temps = psutil.sensors_temperatures()
            if not temps:
                return 'N/A'
            # Try common keys in order of preference
            for key in ('coretemp', 'cpu-thermal', 'cpu_thermal', 'k10temp', 'acpitz'):
                if key in temps and temps[key]:
                    return round(temps[key][0].current, 1)
            # Fallback: first available sensor
            first_key = next(iter(temps))
            if temps[first_key]:
                return round(temps[first_key][0].current, 1)
        except Exception:
            pass
        return 'N/A'

    def _cpu_temp_windows(self):
        """Try WMI query for thermal zone temperature (deci-Kelvin)."""
        try:
            # deci-Kelvin: (K * 10)
            cmd = ['wmic', '/namespace:\\\\root\\wmi', 'PATH', 'MSAcpi_ThermalZoneTemperature', 'get', 'CurrentTemperature']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
            if result.returncode == 0:
                lines = result.stdout.strip().splitlines()
                for line in lines:
                    val = line.strip()
                    if val.isdigit():
                        celsius = (float(val) / 10.0) - 273.15
                        if 0 < celsius < 120:
                            return round(celsius, 1)
        except Exception:
            pass
        return 'N/A'

    def _cpu_temp_macos(self):
        for reader in (
            self._cpu_temp_macos_powermetrics,
            self._cpu_temp_macos_ioreg,
            self._cpu_temp_macos_osx_cpu_temp,
            self._cpu_temp_macos_istats,
        ):
            temp = reader()
            if temp != 'N/A':
                return temp
        return 'N/A'

    def _cpu_temp_macos_powermetrics(self):
        if shutil.which('powermetrics') is None:
            return 'N/A'

        try:
            result = subprocess.run(
                ['powermetrics', '--samplers', 'cpu_power,thermal', '-n', '1'],
                capture_output=True,
                text=True,
                check=True,
                timeout=8,
            )
        except Exception:
            return 'N/A'

        return self._extract_temp_from_text(result.stdout)

    def _cpu_temp_macos_ioreg(self):
        try:
            result = subprocess.run(
                ['ioreg', '-l', '-w', '0', '-r', '-c', 'AppleSmartBattery'],
                capture_output=True,
                text=True,
                check=True,
                timeout=4,
            )
        except Exception:
            return 'N/A'

        for field in ('VirtualTemperature', 'Temperature'):
            match = re.search(rf'"{field}"\s*=\s*(\d+)', result.stdout)
            if not match:
                continue
            try:
                raw_value = int(match.group(1))
            except (TypeError, ValueError):
                continue

            # Apple battery telemetry commonly reports centi-degrees Celsius.
            celsius = raw_value / 100.0
            if 0 <= celsius <= 150:
                return round(celsius, 1)
        return 'N/A'

    def _cpu_temp_macos_osx_cpu_temp(self):
        if shutil.which('osx-cpu-temp') is None:
            return 'N/A'

        try:
            result = subprocess.run(
                ['osx-cpu-temp'],
                capture_output=True,
                text=True,
                check=True,
                timeout=3,
            )
        except Exception:
            return 'N/A'

        return self._extract_temp_from_text(result.stdout)

    def _cpu_temp_macos_istats(self):
        if shutil.which('istats') is None:
            return 'N/A'

        try:
            result = subprocess.run(
                ['istats', 'cpu', 'temp', '--value-only'],
                capture_output=True,
                text=True,
                check=True,
                timeout=4,
            )
        except Exception:
            return 'N/A'

        return self._extract_temp_from_text(result.stdout)

    def _extract_temp_from_text(self, output):
        if not output:
            return 'N/A'

        patterns = (
            r'([\d.]+)\s*°\s*C',
            r'([\d.]+)\s*degC',
            r'([\d.]+)\s*C',
        )

        for pattern in patterns:
            match = re.search(pattern, output, re.IGNORECASE)
            if match:
                try:
                    return round(float(match.group(1)), 1)
                except (TypeError, ValueError):
                    continue
        return 'N/A'

    def _top_processes(self, n=15):
        """Return top N processes by CPU usage with useful metadata."""
        procs = []
        for p in safe_process_iter(['pid', 'name', 'cpu_percent', 'memory_info',
                                    'status', 'username', 'nice']):
            try:
                info = p.info
                cpu = p.cpu_percent(interval=None)
                ram_mb = info['memory_info'].rss / (1024 * 1024) if info['memory_info'] else 0
                procs.append({
                    'pid'    : info['pid'],
                    'name'   : info['name'] or 'unknown',
                    'cpu'    : round(cpu, 2),
                    'ram_mb' : round(ram_mb, 1),
                    'status' : info['status'],
                    'user'   : info['username'],
                    'nice'   : info['nice'],
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass

        return sorted(procs, key=lambda x: x['cpu'], reverse=True)[:n]

    def _all_processes(self):
        """Return dict of pid → basic info for all running processes."""
        result = {}
        for p in safe_process_iter(['pid', 'name', 'cpu_percent', 'memory_info', 'nice', 'status', 'username', 'create_time']):
            try:
                info = p.info
                result[info['pid']] = {
                    'name'   : (info['name'] or '').lower(),
                    'cpu'    : round(p.cpu_percent(interval=None), 2),
                    'ram_mb' : round(info['memory_info'].rss / (1024*1024), 1) if info['memory_info'] else 0,
                    'nice'   : info['nice'],
                    'status' : info.get('status'),
                    'user'   : info.get('username'),
                    'create_time': info.get('create_time'),
                }
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
        return result

    def _active_window(self):
        """
        Get the title of the currently focused window.
        Cross-platform: Linux (xdotool), Windows (win32gui), macOS (AppleScript).
        Returns a string like 'ChatGPT - Google Chrome' or 'Unknown'.
        """
        try:
            if self.platform == 'Linux':
                return self._active_window_linux()
            elif self.platform == 'Windows':
                return self._active_window_windows()
            elif self.platform == 'Darwin':
                return self._active_window_macos()
        except Exception:
            pass
        return 'Unknown'

    def _active_window_linux(self):
        # Method 1: pygetwindow (if installed and X11 display is available)
        try:
            from window_activity import gw
            if gw is not None:
                win = gw.getActiveWindow()
                if win and win.title:
                    return win.title
        except Exception:
            pass

        # Method 2: xdotool (Requires: sudo apt install xdotool)
        try:
            win_id = subprocess.check_output(
                ['xdotool', 'getactivewindow'], stderr=subprocess.DEVNULL
            ).decode().strip()
            title = subprocess.check_output(
                ['xdotool', 'getwindowname', win_id], stderr=subprocess.DEVNULL
            ).decode().strip()
            return title
        except (FileNotFoundError, subprocess.CalledProcessError):
            # xdotool not installed or failed — try wmctrl
            try:
                out = subprocess.check_output(
                    ['wmctrl', '-l'], stderr=subprocess.DEVNULL
                ).decode()
                # Parse active window from _NET_ACTIVE_WINDOW
                active_hex = subprocess.check_output(
                    ['xprop', '-root', '_NET_ACTIVE_WINDOW'], stderr=subprocess.DEVNULL
                ).decode()
                match = re.search(r'0x[\da-fA-F]+', active_hex)
                if match:
                    win_hex = match.group().lower()
                    for line in out.splitlines():
                        if line.lower().startswith(win_hex):
                            return ' '.join(line.split()[3:])
            except Exception:
                pass
        return 'Unknown (install xdotool: sudo apt install xdotool)'

    def _active_window_windows(self):
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or 'Unknown'

    def _active_window_macos(self):
        script = '''
        tell application "System Events"
            set frontApp to name of first application process whose frontmost is true
        end tell
        return frontApp
        '''
        result = subprocess.check_output(
            ['osascript', '-e', script], stderr=subprocess.DEVNULL
        ).decode().strip()
        return result
