# IP Tracker

IM 图片追踪技术演示 —— 利用 IM 客户端加载外部图片时不走代理的特性，通过 HTTP 请求获取对方真实出口 IP。

## 原理

大多数 IM 客户端（QQ/微信等）在加载外部图片 URL 时，不是通过服务端代理拉取，而是客户端直接向图片服务器发起 HTTP 请求。这与邮件追踪像素（Tracking Pixel）完全相同的机制。

对方看到的是一张正常的猫图，完全无感知。

## 快速开始

```bash
pip install -r requirements.txt
python tracker.py
```

默认监听 `http://0.0.0.0:8889`：
- `/` — 数据看板，实时展示所有访问记录
- `/img.jpg` — 追踪图片，访问即记录

## 外网测试

```bash
# 用 ngrok 穿透
ngrok http 8889

# 或用 frp
# 把 ngrok/frp 生成的公网 URL 发给对方即可
```

## 免责声明

本项目仅供网络安全学习和研究用途。请勿用于未经他人同意的隐私侵犯行为。
