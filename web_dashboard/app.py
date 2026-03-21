#!/usr/bin/env python3
"""
硬體監控儀表板 - Web 版 (v10.1)
Framework: NiceGUI
風格: Cyberpunk HUD
Port: 8052
Fix: 修正多連線導致的資料競爭問題
"""

import asyncio
import time
from collections import deque
from datetime import datetime

import psutil
from nicegui import ui, app

# GPU 支援
HAS_NVIDIA = False
try:
    import pynvml
    pynvml.nvmlInit()
    HAS_NVIDIA = True
except Exception:
    HAS_NVIDIA = False

# ============ 設定 ============
HIST_LEN = 150  # 歷史資料長度
REFRESH_MS = 1000  # 更新頻率 (ms)
PORT = 8052

# ============ 顏色主題 (Cyberpunk) ============
THEME = {
    'bg_main': '#020204',
    'bg_panel': '#0a0f14',
    'grid_dim': '#081820',
    'grid_bright': '#004455',
    'cyan_glow': '#00f3ff',
    'cyan_dim': '#008899',
    'magenta_glow': '#ff0055',
    'magenta_dim': '#990033',
    'green_glow': '#00ff66',
    'green_dim': '#008833',
    'blue_glow': '#0088ff',
    'yellow_glow': '#ffcc00',
    'text_main': '#e0f0ff',
    'text_dim': '#406080',
}

# ============ 資料結構 ============
class MonitorData:
    def __init__(self):
        self.start_time = time.time()
        self.metrics = {
            'CPU': {'val': 0, 'peak': 0, 'hist': deque([0] * HIST_LEN, maxlen=HIST_LEN), 'color': THEME['cyan_glow']},
            'RAM': {'val': 0, 'peak': 0, 'hist': deque([0] * HIST_LEN, maxlen=HIST_LEN), 'color': THEME['magenta_glow']},
            'GPU': {'val': 0, 'peak': 0, 'hist': deque([0] * HIST_LEN, maxlen=HIST_LEN), 'color': THEME['green_glow']},
            'VRAM': {'val': 0, 'peak': 0, 'hist': deque([0] * HIST_LEN, maxlen=HIST_LEN), 'color': THEME['blue_glow']},
        }
        self.net = {'up': 0, 'down': 0}
        self.net_io_last = psutil.net_io_counters()
        self.time_last = time.time()
        self._lock = asyncio.Lock()  # 🔒 加鎖防止競爭

    def reset_peaks(self):
        for key in self.metrics:
            self.metrics[key]['peak'] = self.metrics[key]['val']
        self.start_time = time.time()

    async def update(self):
        """更新資料（非同步，帶鎖）"""
        async with self._lock:
            # CPU & RAM
            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent

            self.metrics['CPU']['val'] = cpu
            self.metrics['CPU']['hist'].append(cpu)
            self.metrics['CPU']['peak'] = max(self.metrics['CPU']['peak'], cpu)

            self.metrics['RAM']['val'] = ram
            self.metrics['RAM']['hist'].append(ram)
            self.metrics['RAM']['peak'] = max(self.metrics['RAM']['peak'], ram)

            # GPU
            if HAS_NVIDIA:
                try:
                    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                    util = pynvml.nvmlDeviceGetUtilizationRates(handle)
                    mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
                    gpu = util.gpu
                    vram = (mem.used / mem.total) * 100

                    self.metrics['GPU']['val'] = gpu
                    self.metrics['GPU']['hist'].append(gpu)
                    self.metrics['GPU']['peak'] = max(self.metrics['GPU']['peak'], gpu)

                    self.metrics['VRAM']['val'] = vram
                    self.metrics['VRAM']['hist'].append(vram)
                    self.metrics['VRAM']['peak'] = max(self.metrics['VRAM']['peak'], vram)
                except Exception:
                    pass

            # Network
            net = psutil.net_io_counters()
            now = time.time()
            dt = now - self.time_last
            if dt > 0:
                self.net['up'] = (net.bytes_sent - self.net_io_last.bytes_sent) * 8 / 1_000_000 / dt
                self.net['down'] = (net.bytes_recv - self.net_io_last.bytes_recv) * 8 / 1_000_000 / dt
            self.net_io_last = net
            self.time_last = now

    def get_uptime(self) -> str:
        elapsed = time.time() - self.start_time
        h = int(elapsed // 3600)
        m = int((elapsed % 3600) // 60)
        s = int(elapsed % 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

# 全域資料實例
data = MonitorData()

# 註冊的客戶端（用於廣播更新）
registered_clients = set()

# ============ 全域資料更新任務（單例）============
async def global_data_updater():
    """唯一的資料更新任務，所有頁面共用"""
    while True:
        await data.update()
        await asyncio.sleep(REFRESH_MS / 1000)

# ============ UI 元件 ============
def create_metric_card(name: str, label: str):
    """建立單一指標卡片"""
    with ui.card().classes('bg-transparent border-0 p-0') as card:
        card.style(f'background: {THEME["bg_panel"]}; border: 1px solid {THEME["grid_bright"]}; min-width: 140px;')

        with ui.column().classes('p-3 gap-1'):
            ui.label(label).classes('text-xs font-bold').style(f'color: {THEME["text_dim"]}; font-family: Consolas, monospace;')
            value_label = ui.label('00.0%').classes('text-3xl font-bold').style(f'color: {data.metrics[name]["color"]}; font-family: Consolas, monospace;')
            with ui.row().classes('items-center gap-2'):
                ui.label('PEAK').classes('text-xs').style(f'color: {THEME["text_dim"]}; font-family: Consolas, monospace;')
                peak_label = ui.label('00.0%').classes('text-sm').style(f'color: {THEME["text_main"]}; font-family: Consolas, monospace;')

    return value_label, peak_label, card

def create_net_card(direction: str, icon: str):
    """建立網路卡片"""
    with ui.card().classes('bg-transparent border-0 p-0') as card:
        card.style(f'background: {THEME["bg_panel"]}; border: 1px solid {THEME["grid_bright"]}; min-width: 140px;')

        with ui.column().classes('p-3 gap-1'):
            ui.label(f'{direction} {icon}').classes('text-xs font-bold').style(f'color: {THEME["text_dim"]}; font-family: Consolas, monospace;')
            value_label = ui.label('0.0 Mbps').classes('text-xl font-bold').style(f'color: {THEME["cyan_glow"]}; font-family: Consolas, monospace;')

    return value_label, card

# ============ 主頁面 ============
@ui.page('/')
async def main_page():
    # 頁面樣式
    ui.query('body').style(f'background: {THEME["bg_main"]}; margin: 0; padding: 0;')

    with ui.column().classes('w-full p-4 gap-4'):

        # ===== Header =====
        with ui.row().classes('w-full items-center justify-between'):
            ui.label('SYSTEM_MONITOR // V10.1_WEB').classes('text-lg font-bold').style(
                f'color: {THEME["cyan_glow"]}; font-family: Consolas, monospace; letter-spacing: 2px;'
            )
            async def do_reset():
                data.reset_peaks()
                ui.notify('✓ PEAKS RESET', type='positive', position='top')

            reset_btn = ui.button('⟳ RESET PEAKS', on_click=do_reset).classes('px-4 py-2')
            reset_btn.style(f'''
                background: #1a1a2e;
                color: {THEME["cyan_glow"]};
                border: 2px solid {THEME["cyan_glow"]};
                font-family: Consolas, monospace;
                font-weight: bold;
            ''')

        # ===== Main Layout =====
        with ui.row().classes('w-full gap-4'):

            # --- 左側: 圖表區 ---
            with ui.card().classes('flex-1').style(f'background: {THEME["bg_panel"]}; border: 2px solid {THEME["grid_bright"]};'):
                with ui.element('div').classes('p-2'):
                    ui.label('SYSTEM_DIAGNOSTICS // LIVE_FEED').classes('text-xs font-bold mb-2').style(
                        f'color: {THEME["cyan_dim"]}; font-family: Consolas, monospace;'
                    )
                
                # ECharts 配置
                chart_options = {
                    'backgroundColor': THEME['bg_panel'],
                    'grid': {'left': 40, 'right': 20, 'top': 20, 'bottom': 30},
                    'xAxis': {
                        'type': 'category',
                        'show': False,
                        'data': list(range(HIST_LEN)),
                    },
                    'yAxis': {
                        'type': 'value',
                        'min': 0,
                        'max': 100,
                        'splitLine': {'lineStyle': {'color': THEME['grid_dim']}},
                        'axisLabel': {'color': THEME['text_dim']},
                    },
                    'tooltip': {
                        'trigger': 'axis',
                        'backgroundColor': THEME['bg_main'],
                        'textStyle': {'color': THEME['text_main']},
                    },
                    'legend': {
                        'textStyle': {'color': THEME['text_main']},
                        'top': 0,
                    },
                    'series': [
                        {
                            'name': 'CPU',
                            'type': 'line',
                            'smooth': True,
                            'symbol': 'none',
                            'lineStyle': {'color': THEME['cyan_glow'], 'width': 2},
                            'areaStyle': {'color': THEME['cyan_glow'] + '20'},
                            'data': list(data.metrics['CPU']['hist']),
                        },
                        {
                            'name': 'RAM',
                            'type': 'line',
                            'smooth': True,
                            'symbol': 'none',
                            'lineStyle': {'color': THEME['magenta_glow'], 'width': 2},
                            'areaStyle': {'color': THEME['magenta_glow'] + '20'},
                            'data': list(data.metrics['RAM']['hist']),
                        },
                        {
                            'name': 'GPU',
                            'type': 'line',
                            'smooth': True,
                            'symbol': 'none',
                            'lineStyle': {'color': THEME['green_glow'], 'width': 2},
                            'areaStyle': {'color': THEME['green_glow'] + '20'},
                            'data': list(data.metrics['GPU']['hist']) if HAS_NVIDIA else [],
                        },
                        {
                            'name': 'VRAM',
                            'type': 'line',
                            'smooth': True,
                            'symbol': 'none',
                            'lineStyle': {'color': THEME['blue_glow'], 'width': 2},
                            'areaStyle': {'color': THEME['blue_glow'] + '20'},
                            'data': list(data.metrics['VRAM']['hist']) if HAS_NVIDIA else [],
                        },
                    ],
                }
                chart = ui.echart(chart_options).classes('w-full').style('height: 350px;')

            # --- 右側: 指標面板 ---
            with ui.column().classes('gap-3'):

                # 核心指標
                cpu_val, cpu_peak, _ = create_metric_card('CPU', 'CPU_CORE')
                ram_val, ram_peak, _ = create_metric_card('RAM', 'MEM_SYS')

                # GPU 指標
                if HAS_NVIDIA:
                    gpu_val, gpu_peak, _ = create_metric_card('GPU', 'GPU_UNIT')
                    vram_val, vram_peak, _ = create_metric_card('VRAM', 'VRAM_BUF')
                else:
                    with ui.card().classes('bg-transparent border-0 p-0').style(f'background: {THEME["bg_panel"]}; border: 1px solid {THEME["grid_bright"]}; min-width: 140px;'):
                        with ui.column().classes('p-3 gap-1'):
                            ui.label('GPU_UNIT').classes('text-xs font-bold').style(f'color: {THEME["text_dim"]}; font-family: Consolas, monospace;')
                            ui.label('OFFLINE').classes('text-xl font-bold').style(f'color: {THEME["text_dim"]}; font-family: Consolas, monospace;')
                    gpu_val = gpu_peak = vram_val = vram_peak = None

                # 分隔線
                ui.separator().style(f'background: {THEME["grid_bright"]};')

                # 網路
                up_val, _ = create_net_card('UP', '▲')
                down_val, _ = create_net_card('DOWN', '▼')

                # 分隔線
                ui.separator().style(f'background: {THEME["grid_bright"]};')

                # 時間區
                with ui.row().classes('gap-4'):
                    with ui.card().classes('bg-transparent border-0 p-0').style(f'background: {THEME["bg_panel"]}; border: 1px solid {THEME["grid_bright"]}; min-width: 100px;'):
                        with ui.column().classes('p-2 gap-0'):
                            ui.label('UPTIME').classes('text-xs font-bold').style(f'color: {THEME["text_dim"]}; font-family: Consolas, monospace;')
                            uptime_label = ui.label('00:00:00').classes('text-lg font-bold').style(f'color: {THEME["yellow_glow"]}; font-family: Consolas, monospace;')

                    with ui.card().classes('bg-transparent border-0 p-0').style(f'background: {THEME["bg_panel"]}; border: 1px solid {THEME["grid_bright"]}; min-width: 100px;'):
                        with ui.column().classes('p-2 gap-0'):
                            ui.label('SYS_TIME').classes('text-xs font-bold').style(f'color: {THEME["text_dim"]}; font-family: Consolas, monospace;')
                            time_label = ui.label('00:00:00').classes('text-lg font-bold').style(f'color: {THEME["text_main"]}; font-family: Consolas, monospace;')

    # ===== UI 更新迴圈（只讀取資料，不更新資料）=====
    async def ui_update_loop():
        while True:
            # 更新指標（只讀取）
            cpu_val.text = f"{data.metrics['CPU']['val']:04.1f}%"
            cpu_peak.text = f"{data.metrics['CPU']['peak']:04.1f}%"
            ram_val.text = f"{data.metrics['RAM']['val']:04.1f}%"
            ram_peak.text = f"{data.metrics['RAM']['peak']:04.1f}%"

            if HAS_NVIDIA and gpu_val:
                gpu_val.text = f"{data.metrics['GPU']['val']:04.1f}%"
                gpu_peak.text = f"{data.metrics['GPU']['peak']:04.1f}%"
                vram_val.text = f"{data.metrics['VRAM']['val']:04.1f}%"
                vram_peak.text = f"{data.metrics['VRAM']['peak']:04.1f}%"

            # 更新網路
            up_val.text = f"{data.net['up']:.1f} Mbps"
            down_val.text = f"{data.net['down']:.1f} Mbps"

            # 更新時間
            uptime_label.text = data.get_uptime()
            time_label.text = datetime.now().strftime('%H:%M:%S')

            # 更新圖表
            chart.options['series'][0]['data'] = list(data.metrics['CPU']['hist'])
            chart.options['series'][1]['data'] = list(data.metrics['RAM']['hist'])
            if HAS_NVIDIA:
                chart.options['series'][2]['data'] = list(data.metrics['GPU']['hist'])
                chart.options['series'][3]['data'] = list(data.metrics['VRAM']['hist'])
            chart.update()

            await asyncio.sleep(REFRESH_MS / 1000)

    # 啟動此頁面的 UI 更新迴圈
    asyncio.create_task(ui_update_loop())

# ============ 啟動時啟動全域資料更新任務 ============
@app.on_startup
async def startup():
    """應用啟動時，啟動唯一的資料更新任務"""
    asyncio.create_task(global_data_updater())
    print("✓ 全域資料更新任務已啟動")

# ============ 啟動 ============
if __name__ == '__main__':
    print(f"🦞 硬體監控儀表板啟動中...")
    print(f"   URL: http://localhost:{PORT}")
    print(f"   GPU 支援: {'NVIDIA ✓' if HAS_NVIDIA else '無'}")

    ui.run(
        port=PORT,
        title='Hardware Monitor',
        favicon='🦞',
        dark=True,
        show=False,
        reload=False,
    )
