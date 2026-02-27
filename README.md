# 🦞 硬體監控儀表板

Cyberpunk 風格的即時硬體監控 Web 儀表板，基於 NiceGUI 框架。

![Screenshot](docs/screenshot.png)

## 功能

- **即時監控**：CPU、RAM、GPU、VRAM 使用率
- **網路流量**：上傳/下載速度
- **歷史圖表**：ECharts 繪製的即時趨勢圖
- **Cyberpunk HUD**：科幻風格介面
- **輕量高效**：CPU 使用率 < 3%

## 技術棧

- Python 3.10+
- [NiceGUI](https://nicegui.io/) - Web UI 框架
- [ECharts](https://echarts.apache.org/) - 圖表庫
- psutil - 系統監控
- pynvml - NVIDIA GPU 監控

## 安裝

```bash
cd web_dashboard
pip install -r requirements.txt
```

## 執行

```bash
python app.py
```

開啟瀏覽器訪問 `http://localhost:8052`

## 系統服務（開機自啟）

```bash
# 建立 systemd 服務
sudo cp systemd/hardware-monitor.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable hardware-monitor
sudo systemctl start hardware-monitor
```

## 資料夾結構

```
硬體監控/
├── README.md
├── web_dashboard/
│   ├── app.py              # 主程式
│   └── requirements.txt    # Python 依賴
├── systemd/
│   └── hardware-monitor.service  # systemd 服務檔
└── docs/
    └── screenshot.png
```

## 授權

MIT License
