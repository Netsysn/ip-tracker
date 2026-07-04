"""
IP Tracker - Flask-based demonstration of IM image-tracking technique.

Core mechanism:
  1. Attacker sends an <img> URL to target via IM (QQ/WeChat/etc.)
  2. Target's IM client makes a direct HTTP request to fetch the image
  3. Server logs the target's real source IP, User-Agent, timestamp
  4. Returns a real image so the target sees nothing suspicious

This is the IM equivalent of email tracking pixels, possible because
most IM clients do NOT proxy external image requests.

Run: python tracker.py
Then expose via ngrok/frp if testing over the internet.
"""

import os
import json
import socket
import time
import hashlib
from datetime import datetime, timezone, timedelta
from pathlib import Path
from io import BytesIO

from flask import Flask, request, send_file, render_template_string, redirect, url_for
from PIL import Image, ImageDraw, ImageFont


def get_lan_ip():
    """Get LAN IP by connecting a dummy UDP socket."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "0.0.0.0"

app = Flask(__name__)

DATA_FILE = Path(__file__).parent / "hits.json"
TZ = timezone(timedelta(hours=8))  # China Standard Time


# ── Helpers ──────────────────────────────────────────────────

def load_hits():
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return []


def save_hits(hits):
    DATA_FILE.write_text(json.dumps(hits, ensure_ascii=False, indent=2), encoding="utf-8")


def geo_guess(ip):
    """Rough geo hint from IP (localhost / private / public)."""
    if ip in ("127.0.0.1", "::1", "localhost"):
        return "本机"
    if ip.startswith("192.168.") or ip.startswith("10.") or ip.startswith("172.16."):
        return "局域网"
    # For real deployment, hook up ip-api.com or ipinfo.io here
    return "公网"


def get_real_ip():
    """Extract client IP behind reverse proxies (ngrok, Cloudflare, etc.)."""
    # X-Forwarded-For can be spoofed, but for this demo it's fine.
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real = request.headers.get("X-Real-IP")
    if real:
        return real.strip()
    return request.remote_addr


# ── Tracking pixel image generator ───────────────────────────

def make_tracker_image():
    """Generate a 400x300 JPEG with a cute cat-drawing so it looks like a normal meme."""
    img = Image.new("RGB", (400, 300), color="#F5F0E8")
    draw = ImageDraw.Draw(img)

    # Simple cat face with primitives
    # Ears
    draw.polygon([(100, 80), (80, 30), (140, 65)], fill="#E8A840")
    draw.polygon([(300, 80), (320, 30), (260, 65)], fill="#E8A840")
    # Inner ears
    draw.polygon([(105, 75), (92, 42), (133, 67)], fill="#F0C878")
    draw.polygon([(295, 75), (308, 42), (267, 67)], fill="#F0C878")
    # Face
    draw.ellipse([130, 60, 270, 195], fill="#E8A840", outline="#C88030", width=2)
    # Eyes
    draw.ellipse([160, 105, 190, 135], fill="white", outline="#333", width=2)
    draw.ellipse([210, 105, 240, 135], fill="white", outline="#333", width=2)
    draw.ellipse([172, 115, 182, 125], fill="#333")
    draw.ellipse([222, 115, 232, 125], fill="#333")
    # Nose
    draw.polygon([(197, 140), (203, 140), (200, 147)], fill="#E87890")
    # Mouth
    draw.arc([185, 142, 215, 168], start=0, end=180, fill="#C88030", width=1)
    # Whiskers
    for x, x2, y in [(120, 155, 140), (120, 155, 152), (245, 285, 140), (245, 285, 152)]:
        draw.line([(x, y), (x2, y)], fill="#C88030", width=1)
    # Bottom text
    draw.text((120, 230), "not a tracking pixel :)", fill="#C0B8B0")

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    buf.seek(0)
    return buf


# ── Routes ───────────────────────────────────────────────────

@app.route("/")
def dashboard():
    """View all collected hits."""
    hits = load_hits()
    # Build HTML rows
    rows_html = ""
    for h in reversed(hits):
        dt = h.get("time", "?")
        ip = h.get("ip", "?")
        ua = h.get("ua", "?")[:80]
        geo = h.get("geo", "?")
        via = h.get("via", "?")
        ref = h.get("ref", "-")[:60] if h.get("ref") else "-"

        rows_html += f"""
        <tr>
          <td style="white-space:nowrap">{dt}</td>
          <td style="font-family:monospace;color:#E0554A">{ip}</td>
          <td style="font-size:0.78rem;color:#5C5C64">{geo}</td>
          <td style="font-size:0.72rem;max-width:260px;overflow:hidden;text-overflow:ellipsis">{ua}</td>
          <td style="font-size:0.72rem;max-width:140px;overflow:hidden;text-overflow:ellipsis">{via}</td>
          <td style="font-size:0.72rem;max-width:120px;overflow:hidden;text-overflow:ellipsis">{ref}</td>
        </tr>"""

    if not rows_html:
        rows_html = """<tr><td colspan="6" style="text-align:center;padding:40px;color:#8A8A92">
          还没有人访问过追踪链接。把图片URL发给对方试试。
        </td></tr>"""

    return render_template_string(DASHBOARD_HTML, count=len(hits), rows=rows_html, lan_ip=get_lan_ip())


@app.route("/img.jpg")
@app.route("/img.png")
@app.route("/meme.jpg")
@app.route("/cat.jpg")
def track():
    """The tracking endpoint. Serves a real image, logs everything."""
    ip = get_real_ip()
    ua = request.headers.get("User-Agent", "?")
    ref = request.headers.get("Referer", "")
    via = request.headers.get("Via", "")

    hit = {
        "time": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "ip": ip,
        "geo": geo_guess(ip),
        "ua": ua,
        "ref": ref,
        "via": via,
    }

    hits = load_hits()
    hits.append(hit)
    save_hits(hits)

    # Also print to console for real-time watching
    print(f"\n[HIT] {hit['time']} | {ip} | {geo_guess(ip)} | {ua[:60]}")

    return send_file(make_tracker_image(), mimetype="image/jpeg",
                     download_name="cat_meme.jpg")


# ── Dashboard HTML ────────────────────────────────────────────

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta http-equiv="refresh" content="5">
<title>IP Tracker Dashboard</title>
<style>
  * { box-sizing:border-box; margin:0; padding:0; }
  body {
    background:#F5F5F7; color:#1C1C20; font-family:system-ui,-apple-system,sans-serif;
    line-height:1.6; padding:20px;
  }
  .wrap { max-width:1100px; margin:0 auto; }
  h1 { font-size:1.1rem; font-weight:600; margin-bottom:4px; }
  .sub { color:#8A8A92; font-size:0.78rem; margin-bottom:20px; }

  .info-box {
    background:#fff; border:1px solid #D1D1D6; border-radius:4px;
    padding:16px 20px; margin-bottom:18px; font-size:0.82rem;
  }
  .info-box strong { font-family:monospace; }
  .info-box .url { color:#4078A8; word-break:break-all; }

  .hint {
    background:#FFF3E0; border:1px solid #F0C878;
    border-radius:4px; padding:12px 16px; margin-bottom:18px;
    font-size:0.8rem; color:#8B6914;
  }

  .count-badge {
    display:inline-block; background:#E0554A; color:#fff;
    padding:2px 10px; border-radius:12px; font-size:0.7rem; font-weight:600;
    margin-left:6px;
  }

  table { width:100%; border-collapse:collapse; background:#fff; border:1px solid #D1D1D6; border-radius:4px; overflow:hidden; }
  thead { background:#ECECF0; }
  thead th { padding:10px 14px; text-align:left; font-size:0.7rem; font-weight:600; letter-spacing:0.03em; color:#5C5C64; }
  tbody td { padding:10px 14px; border-top:1px solid #ECECF0; font-size:0.82rem; color:#1C1C20; }
  tbody tr:hover { background:#F8F8FA; }
</style>
</head>
<body>
<div class="wrap">
  <h1>IP Tracker Dashboard <span class="count-badge">{{ count }} hits</span></h1>
  <p class="sub">实时刷新 · 每5秒自动更新 · 控制台同步输出</p>

  <div class="info-box">
    <strong>内网测试：</strong>
    <span class="url">http://{{ lan_ip }}:8889/img.jpg</span>
    <br><strong>外网测试：</strong>先运行 <code>ngrok http 8889</code> 或 <code>frp</code>，再把生成的公网URL发给对方。
  </div>

  <div class="hint">
    原理：IM客户端通常不对图片请求走代理，直接由对方真实IP向服务器发起HTTP请求。
    与邮件追踪像素完全相同的机制。对方看到一张正常图片，完全无感知。
  </div>

  <table>
    <thead>
      <tr>
        <th>时间</th>
        <th>IP 地址</th>
        <th>归属</th>
        <th>User-Agent</th>
        <th>Via</th>
        <th>Referer</th>
      </tr>
    </thead>
    <tbody>
      {{ rows | safe }}
    </tbody>
  </table>
</div>
</body>
</html>"""


# ── Entrypoint ───────────────────────────────────────────────

if __name__ == "__main__":
    print("""
  ╔══════════════════════════════════════════════╗
  ║           IP Tracker v1.0                    ║
  ║                                              ║
  ║  图片追踪地址: http://127.0.0.1:8889/img.jpg ║
  ║  数据看板:     http://127.0.0.1:8889/        ║
  ║                                              ║
  ║  外网测试: ngrok http 8889                   ║
  ╚══════════════════════════════════════════════════╝
    """)
    app.run(host="0.0.0.0", port=8889, debug=True)
