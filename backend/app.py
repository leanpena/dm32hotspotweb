#!/usr/bin/env python3
"""DM32 Hotspot Web: localhost-only manager, cross-platform standard library edition."""
from __future__ import annotations
import configparser, json, os, pathlib, platform, re, shutil, signal, socket, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "frontend"

def _default_data_dir() -> pathlib.Path:
    if os.environ.get("XDG_CONFIG_HOME"):
        return pathlib.Path(os.environ["XDG_CONFIG_HOME"]) / "dm32-hotspot-web"
    if os.name == "nt":
        base = pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home() / "AppData" / "Roaming"))
        return base / "dm32-hotspot-web"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "dm32-hotspot-web"
    return pathlib.Path.home() / ".config" / "dm32-hotspot-web"

DATA = _default_data_dir()
DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
try:
    DATA.chmod(0o700)
except OSError:
    pass

STATE_LOCK = threading.RLock()
EVENTS: list[dict] = []
EVENT_SEQ = 0
PROCESS: subprocess.Popen | None = None
PROCESS_STARTED = 0.0
SIMULATED = os.environ.get("DM32_SIMULATION", "0") == "1"

DEFAULTS = {
    "General": {"Callsign": "", "Id": "", "Timeout": "180", "Duplex": "0", "Daemon": "0"},
    "Log": {"DisplayLevel": "1"},
    "Modem": {
        "Protocol": "uart", "UARTPort": "", "UARTSpeed": "115200",
        "RXFrequency": "", "TXFrequency": "",
        "TXInvert": "1", "RXInvert": "0", "PTTInvert": "0",
        "TXDelay": "100", "RXOffset": "0", "TXOffset": "0",
        "DMRDelay": "0", "RXLevel": "50", "TXLevel": "50", "RFLevel": "100",
        "Trace": "0", "Debug": "0",
    },
    "D-Star": {
        "Enable": "0", "Module": "C", "SelfOnly": "0",
        "AckReply": "1", "AckTime": "750", "AckMessage": "0", "ErrorReply": "1", "RemoteGateway": "0",
    },
    "D-Star Network": {
        "Enable": "0", "GatewayAddress": "127.0.0.1", "GatewayPort": "20010",
        "LocalAddress": "127.0.0.1", "LocalPort": "20011", "Debug": "0",
    },
    "System Fusion": {"Enable": "0", "LowDeviation": "0", "SelfOnly": "0", "TXHang": "4", "RemoteGateway": "0"},
    "System Fusion Network": {
        "Enable": "0", "LocalAddress": "127.0.0.1", "LocalPort": "3200",
        "GatewayAddress": "127.0.0.1", "GatewayPort": "4200", "Debug": "0",
    },
    "M17": {"Enable": "0", "CAN": "0", "SelfOnly": "0", "TXHang": "5", "AllowEncryption": "0"},
    "M17 Network": {
        "Enable": "0", "LocalAddress": "127.0.0.1", "LocalPort": "17011",
        "GatewayAddress": "127.0.0.1", "GatewayPort": "17010", "Debug": "0",
    },
    "P25": {
        "Enable": "0", "NAC": "293", "SelfOnly": "0",
        "OverrideUIDCheck": "0", "RemoteGateway": "0", "SoftId": "0", "TXHang": "5",
    },
    "P25 Network": {
        "Enable": "0", "GatewayAddress": "127.0.0.1", "GatewayPort": "42020",
        "LocalAddress": "127.0.0.1", "LocalPort": "32010", "Debug": "0",
    },
    "NXDN": {"Enable": "0", "RAN": "1", "SelfOnly": "0", "RemoteGateway": "0", "TXHang": "5"},
    "NXDN Network": {
        "Enable": "0", "GatewayAddress": "127.0.0.1", "GatewayPort": "14021",
        "LocalAddress": "127.0.0.1", "LocalPort": "14020", "Debug": "0",
    },
    "DMR": {
        "Enable": "1", "Beacons": "0", "BeaconInterval": "60", "BeaconDuration": "3",
        "ColorCode": "1", "CallHang": "3", "TXHang": "4",
    },
    "DMR Network": {
        "Enable": "0", "LocalAddress": "127.0.0.1", "LocalPort": "62032",
        "GatewayAddress": "", "GatewayPort": "62031", "Jitter": "360",
        "Slot1": "0", "Slot2": "1", "Debug": "0",
    },
}


def settings_path() -> pathlib.Path:
    return DATA / "settings.json"


def profile_name(raw: str, *, decode: bool = False) -> str:
    if decode:
        raw = unquote(raw)
    return re.sub(r"[^A-Za-z0-9 _-]", "", raw or "").strip()[:48]


def app_settings() -> dict:
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def cfg_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("DM32_MMDVM_CONFIG", app_settings().get("config_path") or DATA / "MMDVMHost.ini")).expanduser()


def exe_path() -> str:
    return os.environ.get("DM32_MMDVMHOST", app_settings().get("executable", ""))


def _parse_event_meta(msg: str, category: str) -> tuple[str, str, str]:
    low = msg.lower()
    level = "error" if category == "error" or "error" in low or "fail" in low or "nak" in low else (
        "warn" if "warn" in low or "timeout" in low or "detenido" in low else (
            "ok" if "connected" in low or "iniciado" in low or "guardada" in low or "ack" in low or "logged in" in low else "info"
        )
    )
    proto = "Sistema"
    if "dmr" in low or "slot" in low or "color code" in low or "brandmeister" in low:
        proto = "DMR"
    elif "ysf" in low or "fusion" in low or "c4fm" in low:
        proto = "YSF"
    elif "m17" in low:
        proto = "M17"
    elif "d-star" in low or "dstar" in low:
        proto = "D-Star"
    elif "p25" in low:
        proto = "P25"
    elif "nxdn" in low:
        proto = "NXDN"
    elif "usb" in low or "tty" in low or "com" in low or "puerto" in low or "serial" in low or "modem" in low:
        proto = "USB/Módem"

    detail = "—"
    m_call = re.search(r"(?:Slot\s*(\d+).*?)?from\s+([A-Za-z0-9/_-]+)\s+to\s+([A-Za-z0-9/_ -]+)", msg, re.I)
    if m_call:
        slot = f"TS{m_call.group(1)} · " if m_call.group(1) else ""
        detail = f"{slot}{m_call.group(2)} → {m_call.group(3).strip()}"
    elif "open" in low and ("modem" in low or "port" in low):
        detail = "Apertura de puerto"
    elif "logged in" in low or "connected" in low:
        detail = "Conexión establecida"
    return level, proto, detail[:80]


def event(message: str, category: str = "sistema"):
    global EVENT_SEQ
    safe = re.sub(r"(?i)(password\s*[=:]\s*)\S+", r"\1[oculta]", message)
    level, proto, detail = _parse_event_meta(safe, category)
    with STATE_LOCK:
        EVENT_SEQ += 1
        item = {
            "seq": EVENT_SEQ,
            "time": time.strftime("%H:%M:%S"),
            "date": time.strftime("%Y-%m-%d"),
            "category": category,
            "level": level,
            "protocol": proto,
            "detail": detail,
            "message": safe[:1000],
        }
        EVENTS.append(item)
        del EVENTS[:-1000]


def read_config() -> dict:
    p = cfg_path()
    result = json.loads(json.dumps(DEFAULTS))
    if p.exists():
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        try:
            parser.read(p, encoding="utf-8")
            for section in result:
                if parser.has_section(section):
                    for key in result[section]:
                        if parser.has_option(section, key):
                            result[section][key] = parser.get(section, key)
        except (configparser.Error, OSError) as e:
            raise ValueError(f"INI inválido: {e}")
    # Recognize but never expose any legacy/fork-specific credential keys.
    result["network_password_set"] = False
    return result


def is_valid_serial_port(port: str) -> bool:
    if not port:
        return True
    if port.startswith("/dev/"):
        return True
    if re.fullmatch(r"(?:\\\\\.\\)?COM\d{1,3}", port, re.IGNORECASE):
        return True
    return False


# The DM-32UV hotspot firmware (OpenGD77_HS / OpenDMR) rejects the satellite
# sub-bands with NAK 4; MMDVMHost can stop at startup if SET_FREQ is refused.
BANNED_HOTSPOT_RANGES = ((145_800_000, 146_000_000), (435_000_000, 438_000_000))


def banned_hotspot_frequency(hz: int) -> bool:
    return any(lo <= hz <= hi for lo, hi in BANNED_HOTSPOT_RANGES)


def validate(c: dict) -> list[str]:
    g, m, d, n = (c.get(x, {}) for x in ("General", "Modem", "DMR", "DMR Network"))
    errors = []
    if not re.fullmatch(r"[A-Za-z0-9/]{3,10}", str(g.get("Callsign", ""))):
        errors.append("El callsign debe tener entre 3 y 10 caracteres alfanuméricos o '/'.")
    if not str(g.get("Id", "")).isdigit() or not 1 <= int(g.get("Id", "0") or 0) <= 999999999:
        errors.append("El DMR ID debe ser numérico.")
    port = str(m.get("UARTPort", ""))
    if port and not is_valid_serial_port(port):
        errors.append("El puerto UART debe ser un dispositivo válido (/dev/… en Linux/macOS o COMx en Windows).")
    if m.get("RXFrequency") and m.get("TXFrequency") and m["RXFrequency"] != m["TXFrequency"]:
        errors.append("El DM-32UV en este modo requiere RX y TX en la misma frecuencia simplex.")
    for key in ("RXFrequency", "TXFrequency"):
        val = str(m.get(key, ""))
        if val and (not val.isdigit() or not 1000000 <= int(val) <= 1300000000):
            errors.append(f"{key} debe expresarse en Hz como entero.")
    for key in ("RXFrequency", "TXFrequency"):
        val = str(m.get(key, ""))
        if val.isdigit() and banned_hotspot_frequency(int(val)):
            errors.append("El firmware del DM-32UV rechaza la banda de satélites 145.8–146.0 MHz y 435–438 MHz; elegí otra frecuencia (por ejemplo 438.800 MHz).")
            break
    try:
        cc = int(d.get("ColorCode", "1"))
        assert 0 <= cc <= 15
    except (ValueError, AssertionError):
        errors.append("Color Code debe estar entre 0 y 15.")
    for section, keys in ((m, ("UARTSpeed", "TXDelay", "RXLevel", "TXLevel", "RFLevel")), (n, ("LocalPort", "GatewayPort", "Jitter"))):
        for key in keys:
            if str(section.get(key, "")) and not str(section[key]).isdigit():
                errors.append(f"{key} debe ser un número entero.")
    if n.get("Enable") == "1" and not n.get("GatewayAddress"):
        errors.append("Indica el host de red en GatewayAddress.")
    return errors


def _backup_ini(p: pathlib.Path):
    if p.exists():
        backup = p.with_name(p.name + f".bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(p, backup)
        try:
            backup.chmod(0o600)
        except OSError:
            pass


def _merged_parser(c: dict) -> configparser.ConfigParser:
    """Return a parser with managed values applied on top of the existing INI.

    Sections and keys that this app does not manage (e.g. [MQTT], or extra
    keys inside known sections) are preserved instead of being dropped.
    Comments and blank lines are not preserved (configparser limitation).
    """
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    p = cfg_path()
    if p.is_file():
        existing = configparser.ConfigParser(interpolation=None)
        existing.optionxform = str
        try:
            existing.read(p, encoding="utf-8")
        except (configparser.Error, OSError):
            existing = None
        if existing is not None:
            for section in existing.sections():
                inherited = set(existing.defaults())
                parser[section] = {
                    k: existing.get(section, k, raw=True)
                    for k in existing.options(section)
                    if k not in inherited
                }
    for section, defaults in DEFAULTS.items():
        if not parser.has_section(section):
            parser[section] = {}
        values = c.get(section, defaults)
        for key, default in defaults.items():
            parser[section][key] = str(values.get(key, default))
    return parser


def write_config(c: dict):
    errs = validate(c)
    if errs:
        raise ValueError(" ".join(errs))
    p = cfg_path()
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _backup_ini(p)
    parser = _merged_parser(c)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        parser.write(f)
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    tmp.replace(p)
    event("Configuración MMDVMHost guardada; se conservan las secciones y claves no administradas.")


def render_ini(c: dict) -> str:
    from io import StringIO
    buf = StringIO()
    _merged_parser(c).write(buf)
    return buf.getvalue()


def serial_ports() -> list[dict]:
    out = []
    try:
        from serial.tools import list_ports
        devices = list(list_ports.comports())
    except ImportError:
        devices = []
    for dev in devices:
        p = dev.device
        vendor = f"{dev.vid:04x}" if dev.vid is not None else ""
        product = f"{dev.pid:04x}" if dev.pid is not None else ""
        if os.name == "nt":
            mode = "COM"
            permitted = True
        else:
            try:
                mode = oct(os.stat(p).st_mode & 0o777)
                permitted = os.access(p, os.R_OK | os.W_OK)
            except OSError:
                mode = "N/D"
                permitted = True
        out.append({
            "path": p,
            "manufacturer": dev.description or dev.manufacturer or "Puerto serie",
            "usb_id": f"{vendor}:{product}" if vendor else "",
            "permissions": mode,
            "permitted": permitted,
            "busy": port_busy(p),
        })
    if out:
        return out

    # Built-in fallback when pyserial is unavailable.
    if os.name == "nt":
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
            i = 0
            while True:
                try:
                    name, val, _ = winreg.EnumValue(key, i)
                    out.append({
                        "path": str(val),
                        "manufacturer": str(name).split("\\")[-1] or "Puerto COM",
                        "usb_id": "",
                        "permissions": "COM",
                        "permitted": True,
                        "busy": None,
                    })
                    i += 1
                except OSError:
                    break
        except Exception:
            pass
        return out

    if sys.platform == "darwin":
        globs = ("cu.usb*", "cu.SLAB*", "cu.wch*", "tty.usb*")
    else:
        globs = ("ttyUSB*", "ttyACM*")
    paths = sorted({str(x) for g in globs for x in pathlib.Path("/dev").glob(g)})
    for p in paths:
        vendor = product = ""
        if sys.platform.startswith("linux"):
            sysname = pathlib.Path("/sys/class/tty") / pathlib.Path(p).name / "device"
            try:
                real = sysname.resolve()
                vendor = (real / "../idVendor").resolve().read_text().strip()
                product = (real / "../idProduct").resolve().read_text().strip()
            except OSError:
                vendor = product = ""
        try:
            mode = oct(os.stat(p).st_mode & 0o777)
            permitted = os.access(p, os.R_OK | os.W_OK)
        except OSError:
            mode = "?"
            permitted = False
        out.append({
            "path": p,
            "manufacturer": "USB serial" if vendor else "Dispositivo serie",
            "usb_id": f"{vendor}:{product}" if vendor else "",
            "permissions": mode,
            "permitted": permitted,
            "busy": port_busy(p),
        })
    return out


def port_busy(path: str):
    if os.name == "nt":
        return None
    for cmd in (["fuser", "-s", path], ["lsof", "-t", path]):
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=1, check=False)
            return r.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return None


def host_pids() -> list[int]:
    found = []
    if sys.platform.startswith("linux"):
        for proc in pathlib.Path("/proc").glob("[0-9]*"):
            try:
                cmd = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="ignore")
                if re.search(r"(?:^|/)(?:MMDVMHost|MMDVM-Host)(?:\s|$)", cmd):
                    found.append(int(proc.name))
            except (OSError, ValueError):
                pass
    elif os.name == "nt":
        try:
            r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq MMDVMHost.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=2, check=False)
            for line in r.stdout.splitlines():
                parts = [x.strip('"') for x in line.split(",")]
                if len(parts) >= 2 and parts[1].isdigit() and "mmdvmhost" in parts[0].lower():
                    found.append(int(parts[1]))
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            r = subprocess.run(["pgrep", "-f", "MMDVMHost"], capture_output=True, text=True, timeout=2, check=False)
            for line in r.stdout.splitlines():
                if line.strip().isdigit():
                    found.append(int(line.strip()))
        except (OSError, subprocess.TimeoutExpired):
            pass
    return sorted(set(found))


def get_status() -> dict:
    with STATE_LOCK:
        running = PROCESS is not None and PROCESS.poll() is None
        try:
            radio_port = read_config().get("Modem", {}).get("UARTPort", "")
        except ValueError:
            radio_port = ""
        return {
            "state": "simulado" if SIMULATED else ("ejecutando" if running else "detenido"),
            "simulated": SIMULATED,
            "host_managed": running,
            "os": platform.system(),
            "external_pids": [x for x in host_pids() if not running or x != PROCESS.pid],
            "uptime_seconds": int(time.monotonic() - PROCESS_STARTED) if running else 0,
            "config_path": str(cfg_path()),
            "executable": exe_path(),
            "last_activity": EVENTS[-1] if EVENTS else None,
            "radio": {
                "connected": False,
                "verified": False,
                "port": radio_port,
            },
        }


def drain(proc: subprocess.Popen):
    assert proc.stdout
    for line in iter(proc.stdout.readline, ""):
        event(line.rstrip(), "mmdvmhost")
    proc.stdout.close()


def _port_exists(port: str, ports: list[dict]) -> bool:
    if os.name == "nt":
        up = port.upper().replace("\\\\.\\", "")
        return any(x["path"].upper() == up for x in ports)
    return pathlib.Path(port).exists()


def start_host():
    global PROCESS, PROCESS_STARTED
    if SIMULATED:
        event("Simulación: inicio solicitado; no se abrió puerto ni se transmitió RF.")
        return
    with STATE_LOCK:
        if PROCESS is not None and PROCESS.poll() is None:
            raise ValueError("MMDVMHost ya está iniciado por esta aplicación.")
        others = host_pids()
        if others:
            raise ValueError(f"MMDVMHost ya está activo externamente (PID {', '.join(map(str, others))}).")
        exe = exe_path()
        config = cfg_path()
        c = read_config()
        if not exe or not pathlib.Path(exe).is_file():
            raise ValueError("Configura la ruta de un ejecutable MMDVMHost existente.")
        if not config.exists():
            write_config(c)
        errors = validate(c)
        if errors:
            raise ValueError(" ".join(errors))
        port = c["Modem"].get("UARTPort", "")
        ports = serial_ports()
        if not port or not _port_exists(port, ports):
            raise ValueError("El puerto serie seleccionado no existe.")
        busy = port_busy(port)
        if busy is True:
            raise ValueError("El puerto serie está ocupado por otro proceso.")
        if os.name != "nt" and not os.access(port, os.R_OK | os.W_OK):
            raise ValueError("Sin permisos de lectura/escritura en el puerto; revisa permisos de acceso al dispositivo serie.")
        kwargs = dict(
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        if os.name != "nt":
            kwargs["start_new_session"] = True
        PROCESS = subprocess.Popen([exe, str(config)], **kwargs)
        PROCESS_STARTED = time.monotonic()
        threading.Thread(target=drain, args=(PROCESS,), daemon=True).start()
        event("MMDVMHost iniciado por DM32 Hotspot Web.")


def stop_host():
    global PROCESS
    if SIMULATED:
        event("Simulación: detención solicitada; no se abrió puerto ni se transmitió RF.")
        return
    with STATE_LOCK:
        p = PROCESS
        if p is None or p.poll() is not None:
            PROCESS = None
            return
        p.terminate()
    try:
        p.wait(timeout=8)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=3)
    with STATE_LOCK:
        PROCESS = None
    event("MMDVMHost detenido.")


def _os_perm_solution() -> str:
    if os.name == "nt":
        return "Verifica el puerto COM en el Administrador de dispositivos y cierra cualquier CPS abierto."
    if sys.platform == "darwin":
        return "Usa /dev/cu.* y verifica drivers USB-Serial y permisos en Preferencias del Sistema."
    return "Agrega tu usuario al grupo dialout (Ubuntu/Debian/Fedora) o uucp (Arch) y vuelve a iniciar sesión."


def diagnostics() -> list[dict]:
    exe = exe_path()
    ports = serial_ports()
    config_error = ""
    try:
        c = read_config()
    except ValueError as e:
        config_error = str(e)
        c = json.loads(json.dumps(DEFAULTS))
    port = c.get("Modem", {}).get("UARTPort", "")
    version = "No configurado"
    if exe and pathlib.Path(exe).is_file():
        try:
            x = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=2, check=False)
            lines = (x.stdout + x.stderr).strip().splitlines()
            version = lines[0][:150] if lines else "Ejecutable presente; sin opción --version"
        except (OSError, subprocess.TimeoutExpired):
            version = "Ejecutable no pudo consultarse"
    port_match = next((x for x in ports if x["path"].lower() == port.lower()), None) if port else None
    config_errors = [config_error] if config_error else validate(c)
    return [
        {"name": "Ejecutable MMDVMHost", "ok": bool(exe and pathlib.Path(exe).is_file()), "detail": version, "solution": "Indica la ruta correcta al ejecutable."},
        {"name": "Configuración INI", "ok": not config_errors, "detail": "INI válido para los campos administrados." if not config_errors else " ".join(config_errors), "solution": "Corrige los campos señalados y vuelve a guardar."},
        {"name": "Puerto serie seleccionado", "ok": bool(port and port_match), "detail": port or "No seleccionado", "solution": "Conecta el cable, selecciona el puerto (COMx / ttyUSB / cu.*) y habilita MMDVM en el radio."},
        {"name": "Permisos serie", "ok": bool(port_match and port_match["permitted"]), "detail": port_match["permissions"] if port_match else "Sin dispositivo", "solution": _os_perm_solution()},
        {"name": "Puerto ocupado", "ok": not (port_match and port_match["busy"] is True), "detail": "Ocupado" if (port_match and port_match["busy"] is True) else "Libre / sin conflicto", "solution": "Cierra el otro proceso (CPS o MMDVMHost) que usa el puerto."},
        {"name": "Comunicación con el radio", "ok": False, "detail": "No comprobada: requiere MMDVMHost activo o prueba Web Serial.", "solution": "Inicia el host o prueba el cable desde Radio / conexión USB."},
        {"name": "Conexión a red DMR", "ok": False, "detail": "No comprobada desde el proceso detenido.", "solution": "Revisa el log de MMDVMHost y el servidor BrandMeister / gateway configurado."},
    ]


class Handler(BaseHTTPRequestHandler):
    server_version = "DM32HotspotWeb/0.2"

    def log_message(self, fmt, *args):
        pass

    def _json(self, data, code=200):
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > 200000:
            raise ValueError("Solicitud demasiado grande")
        return json.loads(self.rfile.read(length))

    def _origin_ok(self):
        host = self.headers.get("Host", "")
        if not (host.startswith("127.0.0.1:") or host.startswith("localhost:") or host.startswith("[::1]:")):
            return False
        origin = self.headers.get("Origin")
        return not origin or origin in ("http://" + host, "https://" + host)

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/") and not self._origin_ok():
            return self._json({"error": "Origen local inválido"}, 403)
        try:
            if path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                cursor = int(self.headers.get("Last-Event-ID", "0") or 0)
                try:
                    while True:
                        with STATE_LOCK:
                            batch = [item for item in EVENTS if item.get("seq", 0) > cursor]
                        for item in batch:
                            cursor = item.get("seq", cursor)
                            self.wfile.write(f"id: {cursor}\nevent: log\ndata: {json.dumps(item, ensure_ascii=False)}\n\n".encode())
                        self.wfile.flush()
                        time.sleep(1)
                except (BrokenPipeError, ConnectionResetError):
                    return
            if path == "/api/status":
                return self._json(get_status())
            if path == "/api/ports":
                return self._json(serial_ports())
            if path == "/api/config":
                return self._json(read_config())
            if path == "/api/ini":
                return self._json({"ini": render_ini(read_config()), "path": str(cfg_path())})
            if path == "/api/settings":
                s = app_settings()
                return self._json({"executable": exe_path(), "config_path": str(cfg_path()), "os": platform.system(), "bm_password_set": bool(s.get("bm_password"))})
            if path == "/api/diagnostics":
                return self._json(diagnostics())
            if path == "/api/logs":
                return self._json(EVENTS[-500:])
            if path == "/api/profiles":
                return self._json(sorted(x.stem for x in (DATA / "profiles").glob("*.json")) if (DATA / "profiles").exists() else [])
            if path == "/api/brandmeister":
                req = Request("https://api.brandmeister.network/v2/master/", headers={"User-Agent": "DM32HotspotWeb/0.2"})
                with urlopen(req, timeout=6) as resp:
                    return self._json(json.loads(resp.read().decode("utf-8")))
            if path == "/api/radioid":
                cache_file = DATA / "user.csv"
                q = urlparse(self.path).query
                if "cached=1" in q and cache_file.is_file():
                    raw = cache_file.read_bytes()
                else:
                    try:
                        req = Request("https://radioid.net/static/user.csv", headers={"User-Agent": "DM32HotspotWeb/0.2"})
                        with urlopen(req, timeout=20) as resp:
                            raw = resp.read()
                        cache_file.write_bytes(raw)
                    except Exception:
                        if cache_file.is_file():
                            raw = cache_file.read_bytes()
                        else:
                            raise
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            file = (WEB / "index.html") if path == "/" else (WEB / path.lstrip("/")).resolve()
            if WEB.resolve() not in file.parents and file != WEB.resolve():
                return self._json({"error": "No encontrado"}, 404)
            if not file.is_file():
                return self._json({"error": "No encontrado"}, 404)
            raw = file.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8" if file.suffix == ".html" else "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except Exception as e:
            self._json({"error": str(e)}, 400)

    def do_POST(self):
        if not self._origin_ok():
            return self._json({"error": "Origen local inválido"}, 403)
        path = urlparse(self.path).path
        try:
            if path == "/api/config":
                write_config(self._body())
                return self._json({"ok": True})
            if path == "/api/settings":
                b = self._body()
                cur = app_settings()
                value = {
                    "executable": str(b.get("executable", cur.get("executable", ""))),
                    "config_path": str(b.get("config_path", cur.get("config_path", ""))),
                    "bm_password": str(b["bm_password"]) if "bm_password" in b else cur.get("bm_password", ""),
                }
                if value["executable"] and not pathlib.Path(value["executable"]).is_absolute():
                    raise ValueError("La ruta del ejecutable debe ser absoluta")
                if value["config_path"] and not pathlib.Path(value["config_path"]).is_absolute():
                    raise ValueError("La ruta del INI debe ser absoluta")
                settings_path().write_text(json.dumps(value), encoding="utf-8")
                try:
                    settings_path().chmod(0o600)
                except OSError:
                    pass
                return self._json({"ok": True})
            if path == "/api/start":
                start_host()
                return self._json({"ok": True})
            if path == "/api/stop":
                stop_host()
                return self._json({"ok": True})
            if path == "/api/restart":
                stop_host()
                start_host()
                return self._json({"ok": True})
            if path == "/api/logs/clear":
                with STATE_LOCK:
                    EVENTS.clear()
                return self._json({"ok": True})
            if path == "/api/profiles":
                body = self._body()
                name = profile_name(body.get("name", ""))
                if not name:
                    raise ValueError("Nombre de perfil inválido")
                dest = DATA / "profiles"
                dest.mkdir(exist_ok=True, mode=0o700)
                f = dest / (name + ".json")
                f.write_text(json.dumps(body.get("config", read_config()), ensure_ascii=False, indent=2), encoding="utf-8")
                try:
                    f.chmod(0o600)
                except OSError:
                    pass
                return self._json({"ok": True})
            if path.startswith("/api/profiles/"):
                name = profile_name(path.rsplit("/", 1)[-1], decode=True)
                f = DATA / "profiles" / (name + ".json")
                if not f.is_file():
                    raise ValueError("Perfil no encontrado")
                write_config(json.loads(f.read_text(encoding="utf-8")))
                return self._json({"ok": True})
            return self._json({"error": "No encontrado"}, 404)
        except Exception as e:
            event(str(e), "error")
            return self._json({"error": str(e)}, 400)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--version":
        print("DM32 Hotspot Web 0.2.0")
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--simulate":
        global SIMULATED
        SIMULATED = True
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    event("DM32 Hotspot Web disponible en http://127.0.0.1:8765")
    print("DM32 Hotspot Web: http://127.0.0.1:8765", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_host()
        server.server_close()


if __name__ == "__main__":
    main()
