import collections
import json
import math
import socket
import sys
import time
from PySide6.QtCore import Qt, QThread, Signal, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPolygonF
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QPlainTextEdit
)


class UdpReceiverThread(QThread):
    data_received = Signal(dict, dict)  # (payload, stats)
    status_changed = Signal(str)

    def __init__(self, host="0.0.0.0", port=5005):
        super().__init__()
        self.host = host
        self.port = port
        self._running = True
        self.sock = None

        # Statistik stream
        self._packet_count = 0
        self._last_rx_time = None
        self._intervals_ms = collections.deque(maxlen=40)

    def run(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.bind((self.host, self.port))
            self.sock.settimeout(0.5)
            self.status_changed.emit(f"UDP LISTENING ({self.host}:{self.port})")
        except Exception as e:
            self.status_changed.emit(f"UDP BIND ERROR: {e}")
            return

        while self._running:
            try:
                raw, _ = self.sock.recvfrom(2048)
                now = time.perf_counter()
                payload = json.loads(raw.decode("utf-8"))

                self._packet_count += 1
                interval_ms = 0.0
                if self._last_rx_time is not None:
                    interval_ms = (now - self._last_rx_time) * 1000.0
                    self._intervals_ms.append(interval_ms)
                self._last_rx_time = now

                # Hitung Hz, rata-rata interval, dan jitter (std dev dari interval)
                avg_ms = 0.0
                hz = 0.0
                jitter_ms = 0.0
                if self._intervals_ms:
                    avg_ms = sum(self._intervals_ms) / len(self._intervals_ms)
                    hz = 1000.0 / avg_ms if avg_ms > 0 else 0.0
                    variance = sum((x - avg_ms) ** 2 for x in self._intervals_ms) / len(self._intervals_ms)
                    jitter_ms = math.sqrt(variance)

                stats = {
                    "count": self._packet_count,
                    "interval_ms": interval_ms,
                    "avg_ms": avg_ms,
                    "hz": hz,
                    "jitter_ms": jitter_ms,
                    "raw": raw.decode("utf-8"),
                }
                self.data_received.emit(payload, stats)
            except socket.timeout:
                continue
            except Exception:
                continue

    def stop(self):
        self._running = False
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass


class Vessel2DCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(780, 360)
        self.data = {
            "roll": 0.0,
            "pitch": 0.0,
            "heave": 0.0,
            "heading": 90.0,
            "speed": 3.5,
            "warp_port": 150.0,
            "warp_stbd": 150.0,
            "wave_height": 1.5,
        }
        self._t0 = time.time()

    def update_telemetry(self, d: dict):
        self.data = d
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        p.fillRect(self.rect(), QColor("#0b121a"))

        mid_x = w // 2
        p.setPen(QPen(QColor("#1e2d3d"), 2))
        p.drawLine(mid_x, 10, mid_x, h - 10)

        self._draw_rear_view(p, 0, 0, mid_x, h - 85)
        self._draw_side_view(p, mid_x, 0, w - mid_x, h - 85)
        self._draw_warp_bars(p, 20, h - 70, w - 40, 52)

    def _draw_wave_line(self, p: QPainter, x0: int, width: int, water_y: float, wave_h: float):
        phase = (time.time() - self._t0) * 2.2
        amp = max(2.0, min(26.0, wave_h * 4.8))
        poly = QPolygonF()
        poly.append(QPointF(x0, water_y + 120))
        for dx in range(0, width + 10, 12):
            wy = water_y + math.sin((dx * 0.03) + phase) * amp
            poly.append(QPointF(x0 + dx, wy))
        poly.append(QPointF(x0 + width, water_y + 120))

        p.setBrush(QBrush(QColor(22, 78, 120, 110)))
        p.setPen(QPen(QColor("#38bdf8"), 2))
        p.drawPolygon(poly)

    def _draw_rear_view(self, p: QPainter, x: int, y: int, w: int, h: int):
        p.save()
        p.setClipRect(x, y, w, h)
        cx = x + w / 2
        water_y = y + h * 0.58

        p.setPen(QPen(QColor("#162230"), 1))
        for gx in range(x, x + w, 40):
            p.drawLine(gx, y, gx, y + h)
        for gy in range(y, y + h, 40):
            p.drawLine(x, gy, x + w, gy)

        self._draw_wave_line(p, x, w, water_y, self.data.get("wave_height", 1.5))

        heave_px = -self.data.get("heave", 0.0) * 16.0
        roll_deg = self.data.get("roll", 0.0)

        p.save()
        p.translate(cx, water_y + heave_px)
        p.rotate(roll_deg)

        hull = QPolygonF([
            QPointF(-55, -26),
            QPointF(55, -26),
            QPointF(42, 18),
            QPointF(-42, 18),
        ])
        p.setBrush(QColor("#334155"))
        p.setPen(QPen(QColor("#94a3b8"), 2))
        p.drawPolygon(hull)

        p.setPen(QPen(QColor("#e67e22"), 4))
        p.drawLine(QPointF(-38, -26), QPointF(-28, -72))
        p.drawLine(QPointF(38, -26), QPointF(28, -72))
        p.drawLine(QPointF(-28, -72), QPointF(28, -72))

        p.setBrush(QColor("#1e293b"))
        p.setPen(QPen(QColor("#64748b"), 1.5))
        p.drawRect(-26, -54, 52, 28)

        p.setBrush(QColor("#ef4444"))
        p.drawEllipse(QPointF(-28, -26), 5, 5)
        p.setBrush(QColor("#22c55e"))
        p.drawEllipse(QPointF(28, -26), 5, 5)

        p.restore()

        p.setFont(QFont("Consolas", 11, QFont.Bold))
        p.setPen(QColor("#e2e8f0"))
        p.drawText(x + 16, y + 26, "REAR VIEW (STERN) - ROLL & HEAVE")
        p.setFont(QFont("Consolas", 10))
        p.setPen(QColor("#38bdf8"))
        p.drawText(x + 16, y + 48, f"ROLL : {roll_deg:+.2f}°   HEAVE : {self.data.get('heave', 0.0):+.2f} m")
        p.restore()

    def _draw_side_view(self, p: QPainter, x: int, y: int, w: int, h: int):
        p.save()
        p.setClipRect(x, y, w, h)
        cx = x + w / 2
        water_y = y + h * 0.58

        p.setPen(QPen(QColor("#162230"), 1))
        for gx in range(x, x + w, 40):
            p.drawLine(gx, y, gx, y + h)
        for gy in range(y, y + h, 40):
            p.drawLine(x, gy, x + w, gy)

        self._draw_wave_line(p, x, w, water_y, self.data.get("wave_height", 1.5))

        heave_px = -self.data.get("heave", 0.0) * 16.0
        pitch_deg = self.data.get("pitch", 0.0)

        p.save()
        p.translate(cx, water_y + heave_px)
        p.rotate(-pitch_deg)

        hull = QPolygonF([
            QPointF(-95, -22),
            QPointF(85, -26),
            QPointF(108, -32),
            QPointF(82, 16),
            QPointF(-88, 16),
        ])
        p.setBrush(QColor("#334155"))
        p.setPen(QPen(QColor("#94a3b8"), 2))
        p.drawPolygon(hull)

        p.setBrush(QColor("#475569"))
        p.drawRect(5, -62, 42, 38)
        p.setBrush(QColor("#38bdf8"))
        p.drawRect(32, -56, 12, 14)

        p.setPen(QPen(QColor("#e67e22"), 4))
        p.drawLine(QPointF(-82, -22), QPointF(-92, -62))

        p.restore()

        p.setFont(QFont("Consolas", 11, QFont.Bold))
        p.setPen(QColor("#e2e8f0"))
        p.drawText(x + 16, y + 26, "SIDE VIEW - PITCH & HEADING")
        p.setFont(QFont("Consolas", 10))
        p.setPen(QColor("#facc15"))
        p.drawText(
            x + 16, y + 48,
            f"PITCH: {pitch_deg:+.2f}°   HDG: {self.data.get('heading', 0.0):.1f}°   SPD: {self.data.get('speed', 0.0):.1f} kts"
        )
        p.restore()

    def _draw_warp_bars(self, p: QPainter, x: int, y: int, w: int, h: int):
        p.setBrush(QColor("#111b27"))
        p.setPen(QPen(QColor("#1e2d3d"), 1))
        p.drawRoundedRect(x, y, w, h, 6, 6)

        wp = self.data.get("warp_port", 0.0)
        ws = self.data.get("warp_stbd", 0.0)
        max_len = 600.0
        bar_w = int((w - 220) / 2)

        p.setFont(QFont("Consolas", 10))

        p.setPen(QColor("#f87171"))
        p.drawText(x + 16, y + 22, f"WARP PORT: {wp:.1f} m")
        p.setBrush(QColor("#1e293b"))
        p.setPen(Qt.NoPen)
        p.drawRect(x + 16, y + 30, bar_w, 12)
        p.setBrush(QColor("#ef4444"))
        p.drawRect(x + 16, y + 30, int(bar_w * min(1.0, wp / max_len)), 12)

        sx = x + w // 2 + 10
        p.setPen(QColor("#4ade80"))
        p.drawText(sx, y + 22, f"WARP STBD: {ws:.1f} m")
        p.setBrush(QColor("#1e293b"))
        p.setPen(Qt.NoPen)
        p.drawRect(sx, y + 30, bar_w, 12)
        p.setBrush(QColor("#22c55e"))
        p.drawRect(sx, y + 30, int(bar_w * min(1.0, ws / max_len)), 12)


class UnityUdpViewer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Unity3D UDP 5005 - 2D Receiver & Stream Monitor")
        self.resize(900, 650)
        self.setStyleSheet("background-color: #0b121a; color: #e2e8f0;")

        self.log_paused = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Header
        header = QHBoxLayout()
        title = QLabel("UNITY3D UDP TELEMETRY RECEIVER (PORT 5005)")
        title.setStyleSheet("font-family: Consolas; font-weight: bold; font-size: 13px; color: #38bdf8;")
        self.status_lbl = QLabel("Starting...")
        self.status_lbl.setStyleSheet("font-family: Consolas; font-size: 11px; color: #94a3b8;")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.status_lbl)
        layout.addLayout(header)

        # Canvas 2D
        self.canvas = Vessel2DCanvas()
        layout.addWidget(self.canvas, 1)

        # Strip Statistik Stream (Hz, Interval, Jitter, Total Packet)
        stats_bar = QHBoxLayout()
        self.stats_lbl = QLabel("HZ: 0.0 Hz  |  AVG DT: 0.0 ms  |  JITTER: 0.0 ms  |  PACKETS: 0")
        self.stats_lbl.setStyleSheet(
            "background-color: #162230; color: #4ade80; padding: 6px 10px; "
            "border-radius: 4px; font-family: Consolas; font-size: 11px; font-weight: bold;"
        )
        stats_bar.addWidget(self.stats_lbl, 1)

        self.btn_pause = QPushButton("Pause Log")
        self.btn_pause.setCheckable(True)
        self.btn_pause.setStyleSheet(
            "QPushButton { background-color: #1e293b; color: #e2e8f0; padding: 6px 12px; border: 1px solid #334155; border-radius: 4px; }"
            "QPushButton:checked { background-color: #b45309; color: #ffffff; border-color: #f59e0b; }"
        )
        self.btn_pause.toggled.connect(self._toggle_pause)
        stats_bar.addWidget(self.btn_pause)

        btn_clear = QPushButton("Clear Log")
        btn_clear.setStyleSheet(
            "background-color: #1e293b; color: #e2e8f0; padding: 6px 12px; border: 1px solid #334155; border-radius: 4px;"
        )
        btn_clear.clicked.connect(lambda: self.log_view.clear())
        stats_bar.addWidget(btn_clear)
        layout.addLayout(stats_bar)

        # Console Log
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(150)  # jaga pemakaian memori tetap ringan
        self.log_view.setFixedHeight(140)
        self.log_view.setStyleSheet(
            "background-color: #070c12; color: #94a3b8; border: 1px solid #1e2d3d; "
            "font-family: Consolas; font-size: 10px; padding: 4px;"
        )
        layout.addWidget(self.log_view)

        self.worker = UdpReceiverThread(port=5005)
        self.worker.data_received.connect(self.on_data)
        self.worker.status_changed.connect(self.status_lbl.setText)
        self.worker.start()

    def _toggle_pause(self, checked: bool):
        self.log_paused = checked
        self.btn_pause.setText("Resume Log" if checked else "Pause Log")

    def on_data(self, payload: dict, stats: dict):
        self.canvas.update_telemetry(payload)

        hz = stats["hz"]
        hz_color = "#4ade80" if 18.0 <= hz <= 22.0 else "#facc15"
        self.stats_lbl.setText(
            f"HZ: {hz:5.1f} Hz  |  AVG DT: {stats['avg_ms']:5.1f} ms  |  "
            f"JITTER: ±{stats['jitter_ms']:4.1f} ms  |  PACKETS: {stats['count']}"
        )
        self.stats_lbl.setStyleSheet(
            f"background-color: #162230; color: {hz_color}; padding: 6px 10px; "
            "border-radius: 4px; font-family: Consolas; font-size: 11px; font-weight: bold;"
        )

        if not self.log_paused:
            ts = time.strftime("%H:%M:%S")
            self.log_view.appendPlainText(
                f"[{ts}] #{stats['count']:04d} dt={stats['interval_ms']:5.1f}ms | {stats['raw']}"
            )

    def closeEvent(self, event):
        self.worker.stop()
        self.worker.wait(1000)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = UnityUdpViewer()
    win.show()
    sys.exit(app.exec())