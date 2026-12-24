#!/usr/bin/env python3
"""SEKOLAH DUMPER - client / tools user (v1.2.0).

File ini PUBLIC: tidak ada API key penjual di dalamnya. Semua request dump
dilempar ke backend pribadi (server.py) lewat server_url di config.
"""
from __future__ import annotations

import os
import sys
import csv
import json
import time
import queue
import getpass
import logging
import shutil
import subprocess
import importlib.util
from datetime import datetime
from pathlib import Path
from threading import Thread

CLIENT_VERSION = "1.2.0"


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


BASE_DIR = Path(os.environ.get("SEKOLAH_DUMP_HOME") or (Path.home() / ".sekolah_dump")).expanduser()
LOG_DIR = BASE_DIR / "logs"
CONFIG_PATH = BASE_DIR / "config.json"
ACTIVITY_LOG = LOG_DIR / "activity.log"
INSTALL_LOG = LOG_DIR / "install.log"
DUMPS_DIR = BASE_DIR / "dumps"
BASE_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
DUMPS_DIR.mkdir(parents=True, exist_ok=True)


# ------------------------- SETUP UI (tanpa dependensi) ---------------------
_IS_TTY = sys.stdout.isatty()
_SETUP_ANIM = _IS_TTY and not os.environ.get("SEKOLAH_NO_ANIM")
_SETUP_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
_ANSI_RESET = "\033[0m"
_ANSI_BOLD = "\033[1m"
_ANSI_DIM = "\033[2m"
_ANSI_CYAN = "\033[96m"
_ANSI_GREEN = "\033[92m"
_ANSI_RED = "\033[91m"


def _ansi(code: str, text: str) -> str:
    return f"{code}{text}{_ANSI_RESET}" if _IS_TTY else text


def _setup_header() -> None:
    if _IS_TTY:
        sys.stdout.write("\033[2J\033[H")
    logo = (
        "███████╗███████╗██╗  ██╗ ██████╗ ██╗      █████╗ ██╗  ██╗\n"
        "██╔════╝██╔════╝██║ ██╔╝██╔═══██╗██║     ██╔══██╗██║  ██║\n"
        "███████╗█████╗  █████╔╝ ██║   ██║██║     ███████║███████║\n"
        "╚════██║██╔══╝  ██╔═██╗ ██║   ██║██║     ██╔══██║██╔══██║\n"
        "███████║███████╗██║  ██╗╚██████╔╝███████╗██║  ██║██║  ██║\n"
        "╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝"
    )
    for line in logo.splitlines():
        print(_ansi(_ANSI_BOLD + _ANSI_CYAN, line))
    print(_ansi(_ANSI_BOLD, "             S E T U P   D E P E N D E N S I"))
    print()


def _setup_box(title: str, lines: list[str], color: str = _ANSI_CYAN) -> None:
    content = max([len(line) for line in lines] + [len(title) + 4])
    top = f"╭─ {title} " + "─" * max(0, content - len(title) - 1) + "╮"
    bottom = "╰" + "─" * (len(top) - 2) + "╯"
    print(_ansi(color, top))
    for line in lines:
        print(_ansi(color, "│") + " " + line.ljust(content) + " " + _ansi(color, "│"))
    print(_ansi(color, bottom))


def _run_install_step(label: str, cmd: list[str], logf) -> int:
    proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT)
    if not _SETUP_ANIM:
        print(f"  › {label}")
        return proc.wait()
    start = time.time()
    i = 0
    while proc.poll() is None:
        elapsed = time.time() - start
        sys.stdout.write(
            f"\r  {_ANSI_CYAN}{_SETUP_FRAMES[i % len(_SETUP_FRAMES)]}{_ANSI_RESET} "
            f"{label} {_ANSI_DIM}{elapsed:4.1f}s{_ANSI_RESET}"
        )
        sys.stdout.flush()
        time.sleep(0.08)
        i += 1
    sys.stdout.write("\r" + " " * (len(label) + 26) + "\r")
    sys.stdout.flush()
    return proc.wait()


# ------------------------- AUTO INSTALL DEPENDENSI -------------------------
def _install_log(msg: str) -> None:
    try:
        with open(INSTALL_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{_now_iso()}] {msg}\n")
    except OSError:
        pass


def _ensure_deps() -> None:
    missing = [(module, package) for module, package in (("requests", "requests"), ("rich", "rich"))
               if importlib.util.find_spec(module) is None]
    if not missing:
        return
    needed = [package for _, package in missing]
    pyver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    _install_log("Dependensi belum ada: " + ", ".join(needed))

    _setup_header()
    _setup_box("SETUP DEPENDENSI", [
        f"Paket belum terpasang : {', '.join(needed)}",
        f"Python                : {sys.executable} (v{pyver})",
        f"Log instalasi         : {INSTALL_LOG}",
    ])
    print()

    base_cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    with open(INSTALL_LOG, "a", encoding="utf-8") as logf:
        _install_log("Mulai install dependensi: " + ", ".join(needed))
        rc = _run_install_step("Menginstal paket via pip...", base_cmd + needed, logf)
        if rc != 0:
            _install_log(f"Install normal gagal (exit {rc}), coba --break-system-packages")
            rc = _run_install_step("Menginstal ulang via pip --break-system-packages...",
                                   base_cmd + ["--break-system-packages"] + needed, logf)
        if rc != 0 and shutil.which("apt-get"):
            # Host Debian/Ubuntu tanpa pip: pakai paket distro yang sudah tersedia.
            _install_log("pip gagal, fallback apt-get python3-requests python3-rich")
            rc = _run_install_step("Menginstal paket sistem via apt-get...",
                                   ["apt-get", "install", "-y", "--no-install-recommends",
                                    "python3-requests", "python3-rich"], logf)
    print()
    if rc != 0:
        _install_log(f"INSTALL GAGAL total (exit {rc})")
        _setup_box("INSTALASI GAGAL", [
            f"Kode keluar : {rc}",
            f"Cek log     : {INSTALL_LOG}",
            f"Manual      : {sys.executable} -m pip install {' '.join(needed)}",
        ], _ANSI_RED)
        sys.exit(1)
    _install_log("Dependensi berhasil diinstall: " + ", ".join(needed))
    _setup_box("INSTALASI SELESAI", [
        f"Paket terpasang : {', '.join(needed)}",
        "Status          : OK — membuka tools...",
    ], _ANSI_GREEN)
    print()
    sys.stdout.flush()
    if _SETUP_ANIM:
        time.sleep(0.8)
    os.execv(sys.executable, [sys.executable, *sys.argv])


_ensure_deps()

import requests  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.table import Table  # noqa: E402
from rich.text import Text  # noqa: E402
from rich.markup import escape  # noqa: E402


# ============================================================================
#  KONFIGURASI CLIENT (tanpa API key)
# ============================================================================
DEFAULT_CONFIG = {
    "config_version": 3,
    "server_url": "http://127.0.0.1:8080",  # FILL: alamat backend Olivia, contoh "http://domain:8080"
    "preview_rows": 25,
    "timeout": 120,
}
ENV_OVERRIDES = {"server_url": "SEKOLAH_SERVER_URL"}


def _load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    file_cfg = {}
    existed = CONFIG_PATH.exists()
    if existed:
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                file_cfg = loaded
        except (OSError, ValueError):
            _install_log("config.json rusak, pakai default")
    for key in DEFAULT_CONFIG:
        if key in file_cfg:
            cfg[key] = file_cfg[key]
    dirty = (not existed) or (file_cfg.get("config_version") != DEFAULT_CONFIG["config_version"]) \
        or any(k not in DEFAULT_CONFIG for k in file_cfg)
    for key, env in ENV_OVERRIDES.items():
        val = os.environ.get(env)
        if val:
            cfg[key] = val
    cfg["preview_rows"] = max(1, int(cfg.get("preview_rows", 25)))
    cfg["timeout"] = int(cfg.get("timeout", 120))
    cfg["server_url"] = str(cfg.get("server_url") or DEFAULT_CONFIG["server_url"]).strip().rstrip("/")
    if dirty:
        # Tulis ulang config bersih: field lama (termasuk api_key/api_base) dibuang.
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except OSError:
            pass
    return cfg


CFG = _load_config()

logging.basicConfig(
    filename=str(ACTIVITY_LOG),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    encoding="utf-8",
)
log = logging.getLogger("sekolah-client")


# ------------------------------ API CLIENT ---------------------------------
SESSION = {"token": None, "user": None}


def api_url(path: str) -> str:
    p = str(path).strip()
    if not p.startswith("/"):
        p = "/" + p
    return str(CFG["server_url"]).rstrip("/") + p


def api_call(method: str, path: str, body: dict | None = None, timeout: float = 30) -> dict:
    headers = {"Accept": "application/json", "User-Agent": f"sekolah-dumper-client/{CLIENT_VERSION}"}
    if SESSION.get("token"):
        headers["Authorization"] = "Bearer " + str(SESSION["token"])
    try:
        r = requests.request(method, api_url(path), json=body, headers=headers,
                             timeout=(5, timeout))
    except requests.Timeout:
        return {"ok": False, "code": "network", "message": "Server tidak merespons (timeout)."}
    except requests.RequestException as e:
        return {"ok": False, "code": "network", "message": f"Tidak bisa terhubung ke server ({e.__class__.__name__})."}
    try:
        data = r.json()
    except ValueError:
        return {"ok": False, "code": "bad_response",
                "message": f"Balasan server bukan JSON (HTTP {r.status_code}). Cek backend di {CFG['server_url']} hidup dan URL-nya benar."}
    if not isinstance(data, dict):
        return {"ok": False, "code": "bad_response", "message": "Format balasan server tidak dikenal."}
    return data


def end_session() -> None:
    if SESSION.get("token"):
        api_call("POST", "/api/logout", timeout=8)
    SESSION["token"] = None
    SESSION["user"] = None


# ============================================================================
#  UI
# ============================================================================
console = Console(highlight=False)
ANIM = console.is_terminal and not os.environ.get("SEKOLAH_NO_ANIM")
FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

BANNER = r"""
███████╗███████╗██╗  ██╗ ██████╗ ██╗      █████╗ ██╗  ██╗
██╔════╝██╔════╝██║ ██╔╝██╔═══██╗██║     ██╔══██╗██║  ██║
███████╗█████╗  █████╔╝ ██║   ██║██║     ███████║███████║
╚════██║██╔══╝  ██╔═██╗ ██║   ██║██║     ██╔══██║██╔══██║
███████║███████╗██║  ██╗╚██████╔╝███████╗██║  ██║██║  ██║
╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝
"""

MAINT_BANNER_SLANT = r"""
    __  ______    _____   _______________   _____    _   ______________
   /  |/  /   |  /  _/ | / /_  __/ ____/ | / /   |  / | / / ____/ ____/
  / /|_/ / /| |  / //  |/ / / / / __/ /  |/ / /| | /  |/ / /   / __/   
 / /  / / ___ |_/ // /|  / / / / /___/ /|  / ___ |/ /|  / /___/ /___   
/_/  /_/_/  |_/___/_/ |_/ /_/ /_____/_/ |_/_/  |_/_/ |_/\____/_____/   
"""

FIELD_LABELS = {
    "npsn": "NPSN", "nama_sekolah": "Nama Sekolah", "nama": "Nama Sekolah", "sekolah": "Nama Sekolah",
    "nm_lemb": "Nama Lembaga", "jenjang": "Jenjang", "bentuk_pendidikan": "Bentuk Pendidikan",
    "status_sekolah": "Status Sekolah", "status": "Status", "alamat": "Alamat", "alamat_sekolah": "Alamat",
    "kelurahan": "Kelurahan", "desa": "Desa/Kelurahan", "kecamatan": "Kecamatan", "kabupaten": "Kabupaten",
    "kabupaten_kota": "Kabupaten/Kota", "kota": "Kota", "provinsi": "Provinsi", "kode_pos": "Kode Pos",
    "kode_wilayah": "Kode Wilayah", "email": "Email", "website": "Website", "telp": "Telepon",
    "telepon": "Telepon", "fax": "Fax", "no_telp": "Telepon", "akreditasi": "Akreditasi",
    "tahun_berdiri": "Tahun Berdiri", "tahun_beroperasi": "Tahun Beroperasi", "sk_pendirian": "SK Pendirian",
    "tanggal_sk_pendirian": "Tanggal SK Pendirian", "kepala_sekolah": "Kepala Sekolah",
    "jumlah_siswa": "Jumlah Siswa", "siswa": "Jumlah Siswa", "jumlah_guru": "Jumlah Guru",
    "guru": "Jumlah Guru", "jumlah_rombel": "Jumlah Rombel", "rombel": "Jumlah Rombel",
    "jumlah_pegawai": "Jumlah Pegawai", "operator": "Operator", "yayasan": "Yayasan",
    "kurikulum": "Kurikulum", "kategori": "Kategori", "latitude": "Latitude", "longitude": "Longitude",
    "lintang": "Lintang", "bujur": "Bujur", "daya_listrik": "Daya Listrik", "sumber_listrik": "Sumber Listrik",
    "akses_internet": "Akses Internet", "naungan": "Naungan", "sifat": "Sifat", "npsn_induk": "NPSN Induk",
}
FIELD_ORDER = [
    "npsn", "nama_sekolah", "nama", "sekolah", "nm_lemb", "jenjang", "bentuk_pendidikan", "status_sekolah",
    "status", "akreditasi", "alamat", "alamat_sekolah", "desa", "kelurahan", "kecamatan", "kabupaten_kota",
    "kabupaten", "kota", "provinsi", "kode_pos", "kode_wilayah", "latitude", "longitude", "lintang", "bujur",
    "email", "website", "telp", "telepon", "fax", "no_telp", "kepala_sekolah", "operator", "yayasan",
    "kurikulum", "tahun_berdiri", "tahun_beroperasi", "sk_pendirian", "tanggal_sk_pendirian",
    "jumlah_siswa", "siswa", "jumlah_guru", "guru", "jumlah_rombel", "rombel", "jumlah_pegawai",
    "daya_listrik", "sumber_listrik", "akses_internet", "naungan", "sifat", "kategori",
]


def clear() -> None:
    if console.is_terminal:
        console.clear()


def pause(msg: str = "Tekan Enter untuk lanjut...") -> None:
    try:
        console.input(f"[dim]{msg}[/]")
    except (EOFError, KeyboardInterrupt):
        pass


def ask_line(label: str) -> str:
    try:
        return console.input(f"[bold cyan]?[/] [bold]{escape(label)}:[/] ").strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def ask_secret(label: str) -> str:
    console.print(f"[bold cyan]?[/] [bold]{escape(label)}:[/]", end=" ")
    try:
        if sys.stdin.isatty():
            value = getpass.getpass("")
        else:
            value = input()
    except (EOFError, KeyboardInterrupt):
        return ""
    return value.strip()


def animate(label: str, seconds: float = 1.0, style: str = "cyan") -> None:
    if not ANIM:
        console.print(f"[{style}]{label}...[/]")
        return
    end = time.time() + seconds
    i = 0
    while time.time() < end:
        console.print(f"[{style}]{FRAMES[i % len(FRAMES)]}[/] {label}", end="\r", soft_wrap=True)
        time.sleep(0.07)
        i += 1
    console.print(" " * (len(label) + 6), end="\r", soft_wrap=True)


def valid_username(name: str) -> bool:
    return 3 <= len(name) <= 20 and all(c.isalnum() or c in "._-" for c in name)


def render_banner() -> None:
    console.print(Text(BANNER, style="bold cyan"), justify="center")
    console.print(Text("D U M P E R   ·   N P S N   E D I T I O N", style="bold white"), justify="center")
    console.print()


def render_header(me: dict) -> None:
    user = me["user"]
    render_banner()
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="cyan", justify="right", no_wrap=True)
    grid.add_column()
    grid.add_row("Versi Tools", f"[bold]v{escape(str(me.get('version', '-')))}[/]")
    grid.add_row("Developer", f"[bold]{escape(str(me.get('developer', '-')))}[/]")
    grid.add_row("Login Sebagai", f"[bold]{escape(str(user['username']))}[/] [dim]({escape(str(user['role']))})[/]")
    if user["role"] == "developer":
        token_txt = "[bold magenta]UNLIMITED (developer)[/]"
    else:
        left = int(user.get("tokens", 0))
        color = "green" if left > 0 else "red"
        token_txt = f"[bold {color}]{left}/{me.get('daily_tokens', 0)}[/]"
    grid.add_row("Token", token_txt)
    grid.add_row("Online", f"[bold]{me.get('online', 0)}[/] user")
    api_ok = bool(me.get("api_online"))
    grid.add_row("Status API", Text(("● Online") if api_ok else "● Bermasalah",
                                    style="bold green" if api_ok else "bold red"))
    console.print(Panel(grid, border_style="cyan", padding=(0, 2),
                        title="[bold cyan]SEKOLAH DUMPER[/]", subtitle="[dim]NPSN Edition[/]"))


def render_announcement(me: dict) -> None:
    ann = str(me.get("announcement") or "").strip()
    if ann:
        console.print(Panel(Text("PEMBERITAHUAN: " + ann, style="bold yellow"),
                            title="PEMBERITAHUAN", title_align="left", border_style="yellow"))


def show_maintenance(maint) -> None:
    if isinstance(maint, dict):
        reason = str(maint.get("reason") or maint.get("default_reason") or "").strip()
    else:
        reason = str(maint or "").strip()
    reason = reason or "Sistem sedang dalam perbaikan. Silakan coba lagi beberapa saat lagi."
    clear()
    console.print(Text(MAINT_BANNER_SLANT.strip("\n"), style="bold red"), justify="center")
    console.print(Text("S E D A N G   D I P E R B A I K I", style="bold yellow"), justify="center")
    console.print()
    body = Text()
    body.append("MOHON TUNGGU\n\n", style="bold white")
    body.append(reason, style="bold yellow")
    body.append("\n\nTools akan normal lagi setelah developer menonaktifkan maintenance.", style="dim")
    console.print(Panel(body, title="MAINTENANCE", border_style="red", title_align="center"))
    log.info("Layar maintenance ditampilkan")


# ============================================================================
#  AUTH FLOWS
# ============================================================================
def register_flow() -> bool:
    clear()
    render_banner()
    console.print(Panel("[bold]DAFTAR AKUN BARU[/]\nIsi nama dan password. Password diminta 2 kali biar gak lupa.",
                        border_style="magenta"))
    username = ask_line("Nama (username)")
    if not username:
        return False
    if not valid_username(username):
        console.print(Panel("[bold red]NAMA TIDAK VALID[/]\n3-20 karakter: huruf, angka, titik, underscore, strip.",
                            border_style="red"))
        pause()
        return False
    pw1 = ask_secret("Password")
    if len(pw1) < 4:
        console.print(Panel("[bold red]PASSWORD TERLALU PENDEK[/]\nMinimal 4 karakter.", border_style="red"))
        pause()
        return False
    pw2 = ask_secret("Ulangi password")
    if pw1 != pw2:
        console.print(Panel("[bold red]PASSWORD TIDAK SAMA[/]\nDua kali masukan harus sama biar gak lupa.", border_style="red"))
        pause()
        return False
    animate("Memverifikasi akun baru", 1.2, "cyan")
    resp = api_call("POST", "/api/register", {"username": username, "password": pw1}, timeout=25)
    if not resp.get("ok"):
        console.print(Panel(f"[bold red]DAFTAR GAGAL[/]\n{escape(str(resp.get('message') or 'Pendaftaran ditolak server.'))}",
                            border_style="red"))
        pause()
        return False
    SESSION["token"] = resp.get("token")
    SESSION["user"] = resp.get("user") or {"username": username, "role": "user", "tokens": 0}
    animate("Menyiapkan token harian", 0.6, "green")
    log.info("Registrasi user baru: %s", username)
    daily = resp.get("daily_tokens", 2)
    console.print(Panel(
        f"[bold green]BERHASIL DAFTAR![/]\nSelamat datang, [bold]{escape(username)}[/].\n"
        f"Token harian kamu: [bold green]{daily}[/] — reset otomatis jam 00:00.\nLanjut ke menu utama...",
        border_style="green"))
    if ANIM:
        time.sleep(1.0)
    return True


def login_flow() -> bool:
    clear()
    render_banner()
    console.print(Panel("[bold]LOGIN[/]\nMasukkan nama dan password akun kamu.", border_style="cyan"))
    username = ask_line("Nama (username)")
    password = ask_secret("Password")
    animate("Verifikasi akun", 0.9, "cyan")
    resp = api_call("POST", "/api/login", {"username": username, "password": password}, timeout=25)
    if not resp.get("ok"):
        code = resp.get("code")
        title = "AKUN DIBLOKIR" if code == "banned" else "LOGIN GAGAL"
        msg = str(resp.get("message") or "Nama atau password salah.")
        console.print(Panel(f"[bold red]{title}[/]\n{escape(msg)}", border_style="red"))
        log.warning("Login gagal username=%r code=%s", username, code)
        pause()
        return False
    SESSION["token"] = resp.get("token")
    SESSION["user"] = resp.get("user") or {}
    log.info("Login berhasil: %s (%s)", username, SESSION["user"].get("role"))
    console.print(Panel(f"[bold green]LOGIN BERHASIL[/]\nHalo, [bold]{escape(username)}[/] — selamat datang kembali.",
                        border_style="green"))
    if ANIM:
        time.sleep(0.7)
    return True


def auth_flow():
    while True:
        clear()
        render_banner()
        console.print(Panel(
            "[bold]SELAMAT DATANG DI SEKOLAH DUMPER[/]\n"
            "Dump data sekolah lewat NPSN. Token harian: 2 per akun, reset jam 00:00.",
            border_style="cyan"))
        console.print("[bold cyan]1.[/] Login\n[bold cyan]2.[/] Daftar Akun Baru\n[bold cyan]0.[/] Keluar\n")
        choice = ask_line("Pilih menu")
        if choice == "1":
            if login_flow():
                return SESSION["user"].get("username")
        elif choice == "2":
            if register_flow():
                return SESSION["user"].get("username")
        elif choice in ("0", "q", "exit", "keluar"):
            return None
        elif choice == "":
            continue
        else:
            console.print("[red]Pilihan tidak dikenal.[/]")
            time.sleep(0.6)


# ============================================================================
#  DUMP + RENDER
# ============================================================================
def clear_line() -> None:
    if ANIM:
        console.print("\r" + " " * max(20, console.width - 1) + "\r", end="", soft_wrap=True)


def run_dump_with_spinner(npsn: str) -> dict:
    q: queue.Queue = queue.Queue()

    def worker():
        try:
            q.put(api_call("POST", "/api/dump", {"npsn": npsn}, timeout=int(CFG["timeout"])))
        except Exception as exc:  # noqa: BLE001
            q.put({"ok": False, "code": "network", "message": f"Kesalahan internal klien: {exc.__class__.__name__}"})

    Thread(target=worker, daemon=True).start()
    start = time.time()
    i = 0
    last_draw = 0.0
    try:
        while q.empty():
            now = time.time()
            if now - last_draw >= 0.1:
                line = f"{FRAMES[i % len(FRAMES)]} Mengambil data sekolah... {now - start:4.1f}s"
                if ANIM:
                    console.print(f"[bold cyan]{line}[/]", end="\r", soft_wrap=True)
                elif i == 0:
                    console.print(f"[cyan]{line}[/]")
                last_draw = now
                i += 1
            time.sleep(0.05)
    except KeyboardInterrupt:
        clear_line()
        return {"ok": False, "code": "interrupted",
                "message": "Dibatalkan. Request yang sudah telanjur nyampe server tetap diproses; cek info token."}
    clear_line()
    return q.get()


def prettify_key(key: str) -> str:
    return FIELD_LABELS.get(key, key.replace("_", " ").title())


def format_value(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Ya" if value else "Tidak"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)[:400]
    text = str(value).strip()
    return text if text else "-"


def save_roster_dump(npsn: str, nama: str, result: dict):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = DUMPS_DIR / f"npsn_{npsn}_{stamp}"
    json_path = base.with_suffix(".json")
    csv_path = base.with_suffix(".csv")
    rows = result["rows"]
    payload = {
        "npsn": npsn,
        "sekolah": nama,
        "total_data": len(rows),
        "meta": result.get("meta") or {},
        "saved_at": _now_iso(),
        "data": rows,
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    columns = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    if not columns:
        columns = ["nama"]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})
    return json_path, csv_path


def render_roster(result: dict, npsn: str) -> None:
    rows = result["rows"]
    nama = str(result.get("nama") or "Sekolah tanpa nama")
    total = result.get("total", len(rows))
    limit = int(CFG["preview_rows"])
    json_path, csv_path = save_roster_dump(npsn, nama, result)
    log.info("Roster NPSN=%s tersimpan: %s (%d baris)", npsn, json_path, len(rows))
    clear()
    render_banner()
    console.print(Panel(
        f"[bold green]{escape(nama)}[/]\n"
        f"[cyan]NPSN:[/] [bold]{escape(npsn)}[/]   ·   [green]Data berhasil di-dump[/]\n"
        f"[cyan]Total Data:[/] [bold]{total}[/] siswa   ·   [cyan]Tampil:[/] {min(len(rows), limit)} baris",
        border_style="green", title="INFORMASI SEKOLAH", title_align="left"))
    preview = rows[:limit]
    table = Table(title=f"Daftar Siswa — {escape(nama)}", title_style="bold cyan", border_style="cyan",
                  header_style="bold white on blue", pad_edge=True, padding=(0, 1))
    table.add_column("No", justify="right", style="dim", width=3, no_wrap=True)
    table.add_column("Nama", style="bold white", min_width=18, overflow="fold")
    table.add_column("NISN", style="cyan", width=10, no_wrap=True)
    table.add_column("JK", justify="center", width=2, no_wrap=True)
    table.add_column("Tgl Lahir", style="green", width=10, no_wrap=True)
    table.add_column("Rombel", style="yellow", width=10, no_wrap=True)
    for idx, row in enumerate(preview, 1):
        jk = str(row.get("jenis_kelamin") or "-").upper()
        jk_text = Text(jk, style="bold blue" if jk == "L" else "bold magenta")
        table.add_row(
            str(idx),
            Text(str(row.get("nama") or "-"), style="bold white"),
            escape(str(row.get("nisn") or "-")),
            jk_text,
            escape(str(row.get("tanggal_lahir") or "-")),
            escape(str(row.get("rombel") or "-")),
        )
    console.print(table)
    console.print("[dim]Kolom lengkap (NIK, ibu kandung, tingkat, peserta_didik_id) ada di file JSON/CSV.[/]")
    if len(rows) > len(preview):
        console.print(f"[dim]Menampilkan {len(preview)} dari {len(rows)} siswa. Semua data tersimpan di file:[/]")
    else:
        console.print("[dim]Semua data tersimpan di file:[/]")
    console.print(f"  [green]JSON:[/] {escape(str(json_path))}")
    console.print(f"  [green]CSV :[/] {escape(str(csv_path))}")


def render_school_info(result: dict, npsn: str) -> None:
    info = result.get("info") if isinstance(result.get("info"), dict) else result
    clear()
    render_banner()
    nama = str(result.get("nama") or "Sekolah tanpa nama")
    if not nama or nama == "Sekolah tanpa nama":
        for key in ("nama_sekolah", "nama", "sekolah", "nm_lemb", "name"):
            if info.get(key):
                nama = str(info[key])
                break
    console.print(Panel(
        f"[bold green]{escape(nama)}[/]\n[cyan]NPSN:[/] [bold]{escape(str(info.get('npsn') or npsn))}[/]"
        f"   ·   [green]Data berhasil di-dump[/]",
        border_style="green", title="INFORMASI SEKOLAH", title_align="left"))
    keys = [k for k in FIELD_ORDER if k in info]
    rest = sorted(k for k in info if k not in keys)
    table = Table(title="Detail Sekolah", title_style="bold cyan", border_style="cyan",
                  header_style="bold white on blue", show_lines=True, pad_edge=True)
    table.add_column("No", justify="right", style="dim", width=4)
    table.add_column("Keterangan", style="bold cyan", min_width=22)
    table.add_column("Data", style="white", overflow="fold")
    for idx, key in enumerate(keys + rest, 1):
        val = format_value(info[key])
        table.add_row(str(idx), escape(prettify_key(key)), Text(val, style="green" if val != "-" else "dim"))
    console.print(table)


def render_school(result, npsn: str) -> None:
    if isinstance(result, dict) and result.get("kind") == "roster":
        render_roster(result, npsn)
    elif isinstance(result, dict) and result.get("kind") == "school":
        render_school_info(result, npsn)
    else:
        info = result if isinstance(result, dict) else {}
        render_school_info({"kind": "school", "npsn": npsn, "nama": "", "info": info}, npsn)


def dump_flow(username: str, npsn: str, me: dict):
    user = me["user"]
    is_dev = user["role"] == "developer"
    if me.get("maintenance", {}).get("on") and not is_dev:
        show_maintenance(me["maintenance"])
        pause()
        return "maintenance"
    note = str(me.get("seller_note") or "").strip()
    if note:
        console.print(Panel(f"[bold]CATATAN PENJUAL[/]\n[italic]{escape(note)}[/]",
                            border_style="yellow", title_align="left"))
    resp = run_dump_with_spinner(npsn)
    if resp.get("ok"):
        render_school(resp.get("result"), npsn)
        if not is_dev:
            console.print(f"[dim]Token terpakai 1 — sisa {resp.get('tokens')}/{resp.get('daily_tokens')}. Reset jam 00:00.[/]")
        log.info("Dump sukses NPSN=%s oleh %s", npsn, username)
        pause()
        return None
    code = resp.get("code")
    if code == "maintenance":
        show_maintenance(resp.get("maintenance") or {"reason": resp.get("message", "")})
        pause()
        return "maintenance"
    if code == "banned":
        clear()
        render_banner()
        console.print(Panel("[bold red]AKUN DIBLOKIR[/]\n" + escape(str(resp.get("message") or "Akses dihentikan developer.")),
                            border_style="red"))
        pause()
        return "exit"
    if code == "auth":
        clear()
        render_banner()
        console.print(Panel("[bold red]SESI HABIS[/]\n" + escape(str(resp.get("message") or "Silakan login ulang.")),
                            border_style="red"))
        pause()
        return "exit"
    if code == "interrupted":
        console.print(Panel("[bold yellow]DIBATALKAN[/]\n" + escape(str(resp.get("message") or "Proses dibatalkan.")),
                            border_style="yellow"))
        pause()
        return None
    if code == "no_token":
        console.print(Panel("[bold red]TOKEN HABIS[/]\n" + escape(str(resp.get("message") or "Token harian kamu 0.")),
                            border_style="red"))
        pause()
        return None
    if code == "network":
        console.print(Panel(
            f"[bold red]TIDAK TERHUBUNG KE SERVER[/]\n{escape(str(resp.get('message') or 'Cek koneksi.'))}\n"
            "[dim]Kalau request sempat nyampe, token bisa kepotong — cek info token setelah koneksi balik.[/]",
            border_style="red"))
        pause()
        return None
    if code == "not_found":
        sisa = f"{resp.get('tokens')}/{resp.get('daily_tokens')}"
        console.print(Panel(
            f"[bold yellow]DATA TIDAK DITEMUKAN[/]\n{escape(str(resp.get('message') or 'Sekolah tidak ada di database penjual.'))}\n\n"
            f"[bold green]Token dikembalikan (+1)[/] — sisa token: {sisa}", border_style="yellow"))
        pause()
        return None
    if code == "api_error":
        sisa = f"{resp.get('tokens')}/{resp.get('daily_tokens')}"
        console.print(Panel(
            f"[bold red]GAGAL AMBIL DATA[/]\n{escape(str(resp.get('message') or 'Server penjual bermasalah.'))}\n\n"
            f"[bold green]Token dikembalikan (+1)[/] — sisa token: {sisa}", border_style="red"))
        pause()
        return None
    console.print(Panel(f"[bold red]GAGAL[/]\n{escape(str(resp.get('message') or 'Terjadi kesalahan.'))}",
                        border_style="red"))
    pause()
    return None


def token_info(me: dict) -> None:
    user = me["user"]
    clear()
    render_header(me)
    if user["role"] == "developer":
        body = "Kamu login sebagai developer. Token tidak terbatas (UNLIMITED)."
    else:
        body = (
            f"Token hari ini: [bold green]{user.get('tokens', 0)}/{me.get('daily_tokens', 0)}[/]\n"
            "Reset otomatis jam 00:00.\n\n"
            "Token hanya terpotong kalau data sekolah berhasil di-dump.\n"
            "Kalau data tidak ditemukan / error / kena maintenance, token otomatis kembali."
        )
    console.print(Panel(body, title="INFO TOKEN", border_style="cyan"))
    pause()


# ============================================================================
#  MENU DEVELOPER (remote ke server)
# ============================================================================
def dev_set_announcement(me: dict) -> None:
    current = str(me.get("announcement") or "").strip()
    clear()
    render_banner()
    console.print(Panel(f"Pemberitahuan sekarang:\n[yellow]{escape(current) if current else '(kosong)'}[/]",
                        title="PEMBERITAHUAN", title_align="left", border_style="yellow"))
    text = ask_line("Tulis pemberitahuan baru (kosongkan untuk hapus)")
    resp = api_call("POST", "/api/dev/announcement", {"text": text})
    if resp.get("ok"):
        console.print(Panel("[bold green]PEMBERITAHUAN DISIMPAN[/]\nAkan tampil di menu utama semua user." if text
                            else "[bold green]PEMBERITAHUAN DIHAPUS[/]", border_style="green"))
    else:
        console.print(Panel(f"[bold red]GAGAL[/]\n{escape(str(resp.get('message') or 'Server menolak.'))}", border_style="red"))
    pause()


def dev_list_users() -> None:
    resp = api_call("GET", "/api/dev/users", timeout=25)
    if not resp.get("ok"):
        console.print(Panel(f"[bold red]GAGAL MEMUAT USER[/]\n{escape(str(resp.get('message') or 'Server menolak.'))}",
                            border_style="red"))
        pause()
        return
    users = resp.get("users") or []
    daily = resp.get("daily_tokens", 2)
    window = int(resp.get("online_window_sec", 300))
    clear()
    render_banner()
    now = time.time()
    table = Table(title="DAFTAR USER", title_style="bold magenta", border_style="magenta",
                  header_style="bold white on magenta")
    table.add_column("No", justify="right", style="dim")
    table.add_column("Username")
    table.add_column("Role")
    table.add_column("Token", justify="center")
    table.add_column("Status", justify="center")
    table.add_column("Online Terakhir")
    table.add_column("Terdaftar")
    for i, u in enumerate(users, 1):
        if u.get("role") == "developer":
            tok = "∞"
            name_style = "bold magenta"
        else:
            tok = f"{u.get('tokens', 0)}/{daily}"
            name_style = "bold cyan"
        status = Text("BANNED", style="bold red") if u.get("banned") else Text("AKTIF", style="bold green")
        last_seen = float(u.get("last_seen") or 0)
        if last_seen and now - last_seen < window:
            last = Text("online sekarang", style="bold green")
        elif last_seen:
            mins = int((now - last_seen) // 60)
            last = Text(f"{mins} menit lalu" if mins < 60 else f"{mins // 60} jam lalu", style="dim")
        else:
            last = Text("-", style="dim")
        table.add_row(str(i), Text(str(u.get("username", "-")), style=name_style), str(u.get("role", "-")),
                      tok, status, last, str(u.get("created_at", "-")))
    console.print(table)
    banned_total = sum(1 for u in users if u.get("banned"))
    console.print(f"[dim]Total user: {len(users)} — banned: {banned_total}[/]")
    pause()


def dev_ban(banned: bool) -> None:
    clear()
    render_banner()
    title = "BAN USER" if banned else "UNBAN USER"
    color = "red" if banned else "green"
    console.print(Panel(f"[bold {color}]{title}[/]\nMasukkan username yang mau di-{'ban' if banned else 'unban'}.",
                        border_style=color))
    target = ask_line("Username")
    if not target:
        return
    resp = api_call("POST", "/api/dev/ban", {"username": target, "banned": banned})
    if resp.get("ok"):
        console.print(Panel(f"[bold green]{escape(str(resp.get('message') or 'Beres.'))}[/]", border_style="green"))
    else:
        console.print(Panel(f"[bold red]GAGAL[/]\n{escape(str(resp.get('message') or 'Server menolak.'))}", border_style="red"))
    pause()


def dev_adjust_token(delta: int) -> None:
    clear()
    render_banner()
    action = "TAMBAH TOKEN" if delta > 0 else "POTONG TOKEN"
    color = "green" if delta > 0 else "red"
    console.print(Panel(f"[bold {color}]{action}[/]\n{'+1' if delta > 0 else '-1'} token lewat username.",
                        border_style=color))
    target = ask_line("Username")
    if not target:
        return
    resp = api_call("POST", "/api/dev/token", {"username": target, "delta": delta})
    if resp.get("ok"):
        console.print(Panel(
            f"Token [bold]{escape(str(resp.get('username')))}[/]: [bold]{resp.get('before')}[/] → "
            f"[bold green]{resp.get('after')}[/]\n"
            "[dim]Catatan: reset harian jam 00:00 tetap mengembalikan token ke default sistem.[/]",
            border_style="green"))
    else:
        console.print(Panel(f"[bold red]GAGAL[/]\n{escape(str(resp.get('message') or 'Server menolak.'))}", border_style="red"))
    pause()


def dev_maintenance_menu() -> None:
    while True:
        me = api_call("GET", "/api/me", timeout=20)
        if not me.get("ok"):
            console.print(Panel(f"[bold red]GAGAL MEMUAT STATUS[/]\n{escape(str(me.get('message') or 'Server menolak.'))}",
                                border_style="red"))
            pause()
            return
        maint = me.get("maintenance") or {}
        on = bool(maint.get("on"))
        custom = str(maint.get("custom_reason") or "")
        active = str(maint.get("reason") or "")
        clear()
        render_banner()
        console.print(Panel(
            f"Status: {'[bold red]ON[/]' if on else '[bold green]OFF[/]'}\n"
            f"Alasan aktif: [yellow]{escape(active)}[/]\n"
            f"Sumber alasan: {'custom developer' if custom else 'default sistem'}",
            title="MENU MAINTENANCE", border_style="red" if on else "green"))
        console.print(
            "[bold magenta]1.[/] Aktifkan Maintenance\n"
            "[bold magenta]2.[/] Nonaktifkan Maintenance\n"
            "[bold magenta]3.[/] Ubah Alasan Maintenance\n"
            "[bold magenta]4.[/] Reset Alasan ke Default Sistem\n"
            "[bold magenta]0.[/] Kembali\n")
        choice = ask_line("Pilih")
        if choice == "1":
            resp = api_call("POST", "/api/dev/maintenance", {"on": True})
            console.print("[bold red]MAINTENANCE ON — semua user langsung dihentikan dan melihat layar maintenance.[/]"
                          if resp.get("ok") else f"[red]{escape(str(resp.get('message') or 'Gagal.'))}[/]")
            pause()
        elif choice == "2":
            resp = api_call("POST", "/api/dev/maintenance", {"on": False})
            console.print("[bold green]MAINTENANCE OFF — tools normal lagi.[/]"
                          if resp.get("ok") else f"[red]{escape(str(resp.get('message') or 'Gagal.'))}[/]")
            pause()
        elif choice == "3":
            text = ask_line("Alasan maintenance (kosong = default sistem)")
            resp = api_call("POST", "/api/dev/maintenance", {"reason": text})
            if resp.get("ok"):
                reason_now = (resp.get("maintenance") or {}).get("reason", "")
                if text:
                    console.print("[bold green]Alasan maintenance disimpan.[/]")
                else:
                    console.print(f"[yellow]Dikosongkan — pakai default sistem: {escape(str(reason_now))}[/]")
            else:
                console.print(f"[red]{escape(str(resp.get('message') or 'Gagal.'))}[/]")
            pause()
        elif choice == "4":
            resp = api_call("POST", "/api/dev/maintenance", {"reason": ""})
            if resp.get("ok"):
                reason_now = (resp.get("maintenance") or {}).get("reason", "")
                console.print(f"[bold green]Alasan direset ke default sistem:[/] {escape(str(reason_now))}")
            else:
                console.print(f"[red]{escape(str(resp.get('message') or 'Gagal.'))}[/]")
            pause()
        elif choice in ("0", "q", "kembali", "exit", ""):
            return


def dev_maintenance_info(me: dict) -> None:
    maint = me.get("maintenance") or {}
    custom = str(maint.get("custom_reason") or "")
    default_reason = str(maint.get("default_reason") or "")
    clear()
    render_banner()
    body = Text()
    body.append("Status maintenance: ", style="bold")
    body.append("ON\n" if maint.get("on") else "OFF\n",
                style="bold red" if maint.get("on") else "bold green")
    body.append("Alasan custom developer: ", style="bold cyan")
    body.append((custom or "(belum diisi)") + "\n")
    body.append("Default dari sistem: ", style="bold cyan")
    body.append(default_reason + "\n\n", style="yellow")
    body.append("Keterangan: kalau alasan custom kosong, layar maintenance otomatis\n"
                "menampilkan default sistem di atas. Kalau diisi, alasan custom yang dipakai.", style="dim")
    console.print(Panel(body, title="KETERANGAN MAINTENANCE", title_align="left", border_style="cyan"))
    pause()


def dev_menu(username: str) -> None:
    while True:
        me = api_call("GET", "/api/me", timeout=20)
        if not me.get("ok"):
            console.print(Panel(f"[bold red]GAGAL MEMUAT MENU DEVELOPER[/]\n{escape(str(me.get('message') or ''))}",
                                border_style="red"))
            pause()
            return
        if (me.get("user") or {}).get("role") != "developer":
            return
        maint = me.get("maintenance") or {}
        ann = str(me.get("announcement") or "").strip()
        reason = str(maint.get("custom_reason") or "").strip()
        clear()
        render_header(me)
        status_lines = (
            f"Maintenance: {'[bold red]ON[/]' if maint.get('on') else '[bold green]OFF[/]'}\n"
            f"Pemberitahuan: {('[yellow]' + escape(ann[:70]) + '[/]') if ann else '[dim](kosong)[/]'}\n"
            f"Alasan maintenance: {('[yellow]' + escape(reason[:70]) + '[/]') if reason else '[dim](pakai default sistem)[/]'}"
        )
        console.print(Panel(status_lines, title="[bold magenta]MENU DEVELOPER[/]", border_style="magenta"))
        items = [
            ("1", "Pemberitahuan"),
            ("2", "Lihat User"),
            ("3", "Ban User"),
            ("4", "Unban User"),
            ("5", "Tambah Token (via username)"),
            ("6", "Potong Token (via username)"),
            ("7", "Menu Maintenance (ON/OFF + alasan)"),
            ("8", "Keterangan Maintenance (default sistem)"),
            ("0", "Kembali"),
        ]
        for key, label in items:
            console.print(f"[bold magenta]{key}.[/] {label}")
        console.print()
        choice = ask_line("Pilih menu developer")
        if choice == "1":
            dev_set_announcement(me)
        elif choice == "2":
            dev_list_users()
        elif choice == "3":
            dev_ban(True)
        elif choice == "4":
            dev_ban(False)
        elif choice == "5":
            dev_adjust_token(+1)
        elif choice == "6":
            dev_adjust_token(-1)
        elif choice == "7":
            dev_maintenance_menu()
        elif choice == "8":
            dev_maintenance_info(me)
        elif choice in ("0", "q", "kembali", "exit"):
            return


# ============================================================================
#  MENU USER + MAIN
# ============================================================================
HELP_TEXT = "Ketik NPSN 8 digit untuk dump  ·  i = info token  ·  9 = menu developer (khusus developer)  ·  0 = logout"


def user_loop(username: str) -> None:
    while True:
        me = api_call("GET", "/api/me", timeout=20)
        if not me.get("ok"):
            code = me.get("code")
            clear()
            render_banner()
            if code == "banned":
                console.print(Panel("[bold red]AKUN DIBLOKIR[/]\n"
                                    + escape(str(me.get("message") or "Akses dihentikan developer.")), border_style="red"))
            elif code == "auth":
                console.print(Panel("[bold red]SESI HABIS[/]\n"
                                    + escape(str(me.get("message") or "Silakan login ulang.")), border_style="red"))
            else:
                console.print(Panel(
                    f"[bold red]TIDAK TERHUBUNG KE SERVER[/]\n{escape(str(me.get('message') or 'Cek koneksi.'))}\n"
                    f"[dim]server_url: {escape(str(CFG['server_url']))}[/]", border_style="red"))
            pause()
            end_session()
            return
        user = me["user"]
        maint = me.get("maintenance") or {}
        if maint.get("on") and user["role"] != "developer":
            show_maintenance(maint)
            pause()
            end_session()
            return
        clear()
        render_header(me)
        render_announcement(me)
        if user["role"] != "developer" and int(user.get("tokens", 0)) <= 0:
            console.print(Panel(
                "[bold red]TOKEN HARI INI HABIS (0)[/]\nReset otomatis jam 00:00. "
                "Token kembali kalau dump gagal / data tidak ditemukan.",
                border_style="red", title_align="left"))
        console.print(f"[dim]{HELP_TEXT}[/]\n")
        entry = ask_line("Masukkan NPSN sekolah")
        if not entry:
            continue
        low = entry.lower()
        if low in ("0", "exit", "logout", "q", "keluar"):
            end_session()
            return
        if low in ("i", "info", "token"):
            token_info(me)
            continue
        if low in ("9", "dev", "developer", "menu"):
            if user["role"] == "developer":
                dev_menu(username)
            else:
                console.print(Panel("[bold yellow]MENU DEVELOPER[/]\nKhusus akun developer. Akun kamu user biasa.",
                                    border_style="yellow"))
                pause()
            continue
        npsn = "".join(ch for ch in entry if not ch.isspace())
        if not (npsn.isdigit() and len(npsn) == 8):
            console.print(Panel("[bold red]NPSN TIDAK VALID[/]\nNPSN harus 8 digit angka. Contoh: 20221345",
                                border_style="red"))
            pause()
            continue
        signal = dump_flow(username, npsn, me)
        if signal in ("maintenance", "exit"):
            end_session()
            return


def main() -> None:
    log.info("Client start (v%s) -> %s", CLIENT_VERSION, CFG["server_url"])
    if not CFG["server_url"]:
        console.print(Panel("[bold red]server_url KOSONG[/]\nIsi alamat backend di config.json atau env SEKOLAH_SERVER_URL.",
                            border_style="red"))
        return
    while True:
        try:
            username = auth_flow()
            if username is None:
                clear()
                console.print(Panel("[bold cyan]Terima kasih sudah mampir.[/]\nSampai jumpa lagi!", border_style="cyan"))
                return
            user_loop(username)
        except KeyboardInterrupt:
            console.print("\n[dim]Keluar...[/]")
            return
        except Exception:
            log.exception("Error tak terduga di loop utama")
            console.print(f"[bold red]Terjadi kesalahan tak terduga. Cek log: {escape(str(ACTIVITY_LOG))}[/]")
            return


if __name__ == "__main__":
    main()
