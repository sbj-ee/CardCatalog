# Deploying CardCatalog

This guide covers deploying **CardCatalog** on a Debian 13 LXC container with a read-only NFS mount and private HTTPS reverse proxy (for example, Tailscale Serve or nginx at `https://cardcatalog.example.com`).

## 1. Prerequisites

- Debian 13 (trixie) container or VM with Python 3.11+ and `python3-venv`
- Your digital library mounted **read-only** at `/srv/library` (for example via NFSv4 `ro,noatime,_netdev` in `/etc/fstab`)
- A dedicated system user `cardcatalog` and writable data directory `/var/lib/cardcatalog`

## 2. Mount the Library Read-Only

Example `/etc/fstab` entry for a NAS export:

```fstab
nas.example.com:/volume1/library  /srv/library  nfs4  ro,noatime,_netdev  0  0
```

Mount and verify read-only access:

```bash
sudo mkdir -p /srv/library
sudo mount /srv/library
ls /srv/library
```

## 3. Install CardCatalog

```bash
sudo useradd --system --home-dir /var/lib/cardcatalog --shell /usr/sbin/nologin cardcatalog
sudo mkdir -p /opt/cardcatalog /var/lib/cardcatalog /etc/cardcatalog
sudo chown cardcatalog:cardcatalog /var/lib/cardcatalog

sudo git clone https://github.com/sbj-ee/CardCatalog.git /opt/cardcatalog
cd /opt/cardcatalog
sudo python3 -m venv .venv
sudo .venv/bin/pip install --upgrade pip
sudo .venv/bin/pip install .
```

## 4. Configure Environment & Systemd

```bash
sudo cp /opt/cardcatalog/deploy/cardcatalog.env.sample /etc/cardcatalog/cardcatalog.env
sudo chmod 640 /etc/cardcatalog/cardcatalog.env
sudo chown root:cardcatalog /etc/cardcatalog/cardcatalog.env

# Review /etc/cardcatalog/cardcatalog.env to confirm CARDCATALOG_LIBRARY_ROOT
# and CARDCATALOG_FILENAME_ONLY_FOLDERS match your library layout.

sudo cp /opt/cardcatalog/deploy/cardcatalog.service /etc/systemd/system/cardcatalog.service
sudo systemctl daemon-reload
sudo systemctl enable --now cardcatalog
sudo systemctl status cardcatalog
```

## 5. Run a Manual Scan Anytime

```bash
sudo -u cardcatalog /opt/cardcatalog/.venv/bin/python -m cardcatalog scan
```

Or click **Rescan** in the web UI (`POST /api/scan`). Rescans never overwrite user-edited fields or notes.

## 6. Private HTTPS Access (Tailscale Serve Example)

Keep CardCatalog bound to `127.0.0.1:8080` and terminate HTTPS privately on your tailnet (with Funnel **off**):

```bash
sudo tailscale serve --bg http://127.0.0.1:8080
sudo tailscale serve status
```

Then open `https://cardcatalog.example.com` from desktop, iPad, or phone.
