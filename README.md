<p align="center">
  <img src="assets/banner.svg" alt="Sekolah Dumper — NPSN Edition" width="100%">
</p>

<p align="center">
  <a href="#-fitur"><img alt="Version" src="https://img.shields.io/badge/version-1.2.0-7c3aed?style=for-the-badge"></a>
  <a href="#-quick-start"><img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-0ea5e9?style=for-the-badge&logo=python&logoColor=white"></a>
  <img alt="Architecture" src="https://img.shields.io/badge/client-%E2%86%94%20backend-ec4899?style=for-the-badge">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge"></a>
</p>

<p align="center">
  <b>CLI toolkit untuk dump data sekolah lewat NPSN.</b><br>
  Client publik tanpa API key · backend privat pegang key · token harian · menu developer · auto-save JSON &amp; CSV.
</p>

---

<p align="center">
  <img src="assets/preview.svg" alt="Preview terminal Sekolah Dumper" width="100%">
</p>

## ✨ Fitur

- **Token harian** — 2 token per akun, reset otomatis jam 00:00.
- **Refund otomatis** — token kembali kalau data tidak ditemukan, API error, kena rate limit, atau dibatalkan maintenance.
- **Dua role** — user biasa dan developer dengan menu khusus.
- **Panel developer** — pemberitahuan, daftar user, ban/unban, tambah/potong token, maintenance ON/OFF + alasan.
- **Maintenance real-time** — proses dump yang sedang jalan berhenti, token di-refund, layar maintenance ASCII muncul.
- **Auto-save hasil** — setiap dump sukses tersimpan lengkap sebagai `.json` + `.csv`.
- **Auto-install dependensi** — run pertama otomatis install `requests` dan `rich`, log tersimpan.
- **ASCII UI** — banner, tabel berwarna, spinner, status API hijau/merah, info online user.
- **API key aman** — client publik tidak pernah menyimpan API key penjual; semua lewat backend.

## 🧭 Arsitektur

```mermaid
flowchart LR
    U["CLI User<br/>sekolah_dump.py"] -->|"Bearer session"| S["Backend<br/>server.py"]
    D["Developer Menu"] -->|"role developer"| S
    S -->|"SQLite<br/>users · sessions · settings"| DB[("server_db.sqlite3")]
    S -->|"?apikey=...&query=NPSN"| API["API Dump Penjual"]
    API -->|"JSON roster siswa"| S
    S -->|"token + hasil"| U
```

- **`sekolah_dump.py`** — client publik. Tidak berisi API key. Semua request ke `server_url`.
- **`server/server.py`** — backend privat. Pegang API key, atur token, ban, maintenance, dan pemberitahuan.
- **`server/server_config.json`** — rahasia. Tidak pernah ikut ke Git (lihat `.gitignore`).

## 🚀 Quick Start

### 1. Backend (server / VPS privat)

```bash
git clone https://github.com/USERNAME/sekolah-dump.git
cd sekolah-dump/server
cp server_config.example.json server_config.json
# edit server_config.json: isi api_key penjual + ganti dev_password
python3 server.py
```

Default listen di `0.0.0.0:8080`. Bisa juga lewat env:

```bash
DORKMUX_API_KEY="api-key-penjual" \
SEKOLAH_SERVER_PORT=8080 \
SEKOLAH_DEV_PASSWORD="password-developer-baru" \
python3 server.py
```

### 2. Client (mesin user)

```bash
python3 sekolah_dump.py
# atau arahkan ke backend:
SEKOLAH_SERVER_URL="http://IP-SERVER:8080" python3 sekolah_dump.py
```

Atau set permanen di `~/.sekolah_dump/config.json`:

```json
{
  "config_version": 3,
  "server_url": "http://IP-SERVER:8080",
  "preview_rows": 25,
  "timeout": 120
}
```

> Run pertama client otomatis install `requests` + `rich`. Log: `~/.sekolah_dump/logs/install.log`.

## 🎮 Cara Pakai

### User

| Input | Fungsi |
|---|---|
| `20310443` | Dump data sekolah dengan NPSN 8 digit |
| `i` / `info` / `token` | Lihat info token hari ini |
| `9` / `dev` | Buka menu developer (khusus role developer) |
| `0` / `exit` / `logout` / `q` | Logout |

### Developer

Login pakai akun `developer`, lalu pilih menu `9`:

| Menu | Fungsi |
|---|---|
| `1` | Atur / hapus pemberitahuan |
| `2` | Lihat daftar user |
| `3` | Ban user |
| `4` | Unban user |
| `5` | Tambah token via username |
| `6` | Potong token via username |
| `7` | Menu maintenance (ON/OFF, ubah alasan, reset ke default) |
| `8` | Keterangan maintenance |
| `0` | Kembali |

**Maintenance default:** jika alasan custom dikosongkan, layar maintenance memakai default sistem:

> Sistem sedang dalam perbaikan. Silakan coba lagi beberapa saat lagi.

## ⚙️ Konfigurasi

### Client — `~/.sekolah_dump/config.json`

| Field | Default | Keterangan |
|---|---|---|
| `server_url` | `http://127.0.0.1:8080` | Alamat backend |
| `preview_rows` | `25` | Jumlah baris tabel yang tampil di layar |
| `timeout` | `120` | Timeout request dump (detik) |

Env override: `SEKOLAH_SERVER_URL`, `SEKOLAH_DUMP_HOME`, `SEKOLAH_NO_ANIM`.

### Backend — `server/server_config.json`

| Field | Default | Keterangan |
|---|---|---|
| `bind` | `0.0.0.0` | Interface listen |
| `port` | `8080` | Port backend |
| `api_base` | `https://api.dorkmux1337.my.id` | Base URL API penjual |
| `api_key` | `ISI_API_KEY_PENJUAL_DI_SINI` | API key penjual — **rahasia** |
| `dump_path` | `/dumpsekolah` | Endpoint dump |
| `api_key_param` | `apikey` | Nama query param API key |
| `query_param` | `query` | Nama query param NPSN |
| `dev_username` | `developer` | Username developer |
| `dev_password` | `ganti-password-developer` | Password developer — **ganti** |
| `daily_tokens` | `2` | Token harian per user |
| `online_window_sec` | `300` | Jendela hitung user online |
| `upstream_timeout` | `90` | Timeout request ke API penjual (detik) |

Env override: `DORKMUX_API_KEY`, `SEKOLAH_SERVER_PORT`, `SEKOLAH_SERVER_BIND`, `SEKOLAH_DEV_PASSWORD`, `SEKOLAH_SERVER_HOME`.

## 📁 Struktur Project

```text
sekolah-dump/
├── .github/workflows/ci.yml        # compile check + guard config rahasia
├── assets/
│   ├── banner.svg                  # banner README
│   └── preview.svg                 # preview UI terminal
├── server/
│   ├── server.py                   # backend privat (pegang API key)
│   └── server_config.example.json  # template config tanpa key
├── sekolah_dump.py                 # client publik (tanpa API key)
├── requirements.txt
├── LICENSE
└── README.md
```

## 🔐 Keamanan

- `server/server_config.json`, `*.sqlite3`, `logs/`, `dumps/`, dan `.env` sudah masuk `.gitignore`.
- Workflow CI menolak commit kalau `server/server_config.json` ikut ter-track.
- Kalau API key pernah terlanjur ter-commit, minta penjual rotate key lalu ganti di `server_config.json`.
- Untuk akses publik, taruh backend di belakang reverse proxy HTTPS dan batasi port langsung dengan firewall.

## 🗺️ Roadmap

- [x] Client-server split (API key tidak di client)
- [x] Token harian + refund otomatis
- [x] Maintenance real-time dengan batalkan proses
- [x] Auto-save JSON + CSV
- [x] Tampilan README + banner SVG
- [ ] Mode tracing / debug log opsional
- [ ] Filter tampilan berdasarkan rombel / tingkat
- [ ] Paket rilis executable (PyInstaller)

## 📄 License

[MIT](LICENSE) © 2026 olltaterfx
