import socket
import sys
from PySide6.QtCore import Qt, QThread, Signal, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel

class NmeaClientThread(QThread):
    data_updated = Signal(dict)
    status_changed = Signal(str)

    def __init__(self, host="127.0.0.1", port=5050):
        super().__init__()
        self.host = host
        self.port = port
        self._running = True
        self.telemetry = {
            "lat": "-6.1256", "lon": "106.8295", "hdg": 0.0, "spd": 0.0,
            "temp": 28.0, "depth": 120.0, "spread": 45.0, "headrope": 65.0,
            "opening": 12.0, "catch": 0.0, "warp_p": 150.0, "warp_s": 150.0,
            "ten_p": 1200.0, "ten_s": 1200.0
        }

    def run(self):
        try:
            sock = socket.create_connection((self.host, self.port), timeout=5)
            self.status_changed.emit(f"NMEA CONNECTED ({self.host}:{self.port})")
            buf = ""
            while self._running:
                chunk = sock.recv(1024).decode("ascii", errors="ignore")
                if not chunk:
                    break
                buf += chunk
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    self._parse(line.strip())
        except Exception as e:
            self.status_changed.emit(f"DISCONNECTED: {e}")

    def _parse(self, line: str):
        if not line.startswith("$") or "*" not in line:
            return
        parts = line.split("*")[0].split(",")
        tag = parts[0]
        try:
            if tag == "$HEHDT":
                self.telemetry["hdg"] = float(parts[1])
            elif tag == "$SDDPT":
                self.telemetry["depth"] = float(parts[1])
            elif tag == "$YXMTW":
                self.telemetry["temp"] = float(parts[1])
            elif tag == "$GPRMC":
                self.telemetry["spd"] = float(parts[7])
                self.telemetry["lat"] = f"{parts[3]} {parts[4]}"
                self.telemetry["lon"] = f"{parts[5]} {parts[6]}"
            elif tag == "$PSIMP" and parts[1] == "TRL":
                self.telemetry["spread"] = float(parts[2])
                self.telemetry["headrope"] = float(parts[3])
                self.telemetry["opening"] = float(parts[4])
                self.telemetry["catch"] = float(parts[5])
            elif tag == "$PTSAL":
                self.telemetry["warp_p"] = float(parts[1])
                self.telemetry["warp_s"] = float(parts[2])
                self.telemetry["ten_p"] = float(parts[3])
                self.telemetry["ten_s"] = float(parts[4])
            self.data_updated.emit(self.telemetry.copy())
        except (IndexError, ValueError):
            pass

    def stop(self):
        self._running = False


class TrawlCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.t = {
            "spread": 45.0, "headrope": 65.0, "opening": 12.0, "catch": 15.0,
            "warp_p": 150.0, "warp_s": 150.0, "ten_p": 1200.0, "ten_s": 1200.0
        }
        self.setMinimumSize(640, 420)

    def update_data(self, data: dict):
        self.t = data
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # Background #111822 & Grid #1a2533
        p.fillRect(self.rect(), QColor("#111822"))
        p.setPen(QPen(QColor("#1a2533"), 1))
        for x in range(0, w, 40):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, 40):
            p.drawLine(0, y, w, y)

        cx = w / 2
        stern_y = 65

        # Buritan kapal
        p.setBrush(QColor("#2c3e50"))
        p.setPen(QPen(QColor("#8d9eb5"), 2))
        p.drawRoundedRect(int(cx - 28), 15, 56, 50, 8, 8)
        p.setPen(QColor("#ffffff"))
        p.drawText(int(cx - 22), 45, "STERN")

        # Hitung posisi pintu (otterboard) berdasarkan door_spread dan panjang warp
        half_spread_px = max(35, min(w * 0.36, self.t["spread"] * 3.0))
        warp_diff_px = (self.t["warp_s"] - self.t["warp_p"]) * 1.5
        door_base_y = stern_y + 150
        port_door = QPointF(cx - half_spread_px, door_base_y - warp_diff_px)
        stbd_door = QPointF(cx + half_spread_px, door_base_y + warp_diff_px)

        # Tali Warp
        p.setPen(QPen(QColor("#8d9eb5"), 2, Qt.SolidLine))
        p.drawLine(QPointF(cx - 18, stern_y), port_door)
        p.drawLine(QPointF(cx + 18, stern_y), stbd_door)

        # Garis Door Spread
        p.setPen(QPen(QColor("#4ea8de"), 1.5, Qt.DashLine))
        p.drawLine(port_door, stbd_door)

        # Posisi Jaring & Cod-end
        net_y = max(port_door.y(), stbd_door.y()) + 70
        wing_half = half_spread_px * 0.42
        wing_p = QPointF(cx - wing_half, net_y)
        wing_s = QPointF(cx + wing_half, net_y)
        codend = QPointF(cx, net_y + 115)

        # Sweep cables
        p.setPen(QPen(QColor("#8d9eb5"), 1.5))
        p.drawLine(port_door, wing_p)
        p.drawLine(stbd_door, wing_s)

        # Jaring (warna berubah sedikit sesuai persentase tangkapan)
        catch_ratio = min(1.0, self.t["catch"] / 100.0)
        net_color = QColor(int(40 + 180 * catch_ratio), int(160 - 80 * catch_ratio), 90, 90)
        p.setBrush(QBrush(net_color))
        p.setPen(QPen(QColor("#2ecc71"), 2))
        poly = QPolygonF([wing_p, QPointF(cx, net_y - 12), wing_s, codend])
        p.drawPolygon(poly)

        # Gambar Otterboard
        p.setBrush(QColor("#e67e22"))
        p.setPen(QPen(QColor("#ffffff"), 1))
        p.drawRect(int(port_door.x() - 6), int(port_door.y() - 12), 12, 24)
        p.drawRect(int(stbd_door.x() - 6), int(stbd_door.y() - 12), 12, 24)

        # Label Telemetri
        p.setFont(QFont("Consolas", 10))
        p.setPen(QColor("#4ea8de"))
        p.drawText(int(cx - 55), int((port_door.y() + stbd_door.y()) / 2 - 8), f"Spread: {self.t['spread']:.1f} m")
        p.setPen(QColor("#f1c40f"))
        p.drawText(int(port_door.x() - 95), int(port_door.y() + 5), f"W:{self.t['warp_p']:.0f}m\nT:{self.t['ten_p']:.0f}kg")
        p.drawText(int(stbd_door.x() + 14), int(stbd_door.y() + 5), f"W:{self.t['warp_s']:.0f}m\nT:{self.t['ten_s']:.0f}kg")
        p.setPen(QColor("#ffffff"))
        p.drawText(int(cx - 45), int(codend.y() + 20), f"Catch: {self.t['catch']:.1f}%")


class TrawlDisplayWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Fishing Gear Monitor - NMEA 0183")
        self.resize(760, 520)
        self.setStyleSheet("background-color: #0b121a; color: #e2e8f0;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        # Top Telemetry Bar
        self.top_bar = QLabel("GPS: -- | HDG: -- | SPD: -- | TEMP: -- | DEPTH: --")
        self.top_bar.setStyleSheet(
            "background-color: #162230; padding: 8px; border-radius: 4px; font-family: Consolas; font-size: 12px;"
        )
        layout.addWidget(self.top_bar)

        self.canvas = TrawlCanvas()
        layout.addWidget(self.canvas, 1)

        self.status_bar = QLabel("Connecting...")
        self.status_bar.setStyleSheet("color: #94a3b8; font-size: 11px; padding: 2px 4px;")
        layout.addWidget(self.status_bar)

        self.worker = NmeaClientThread()
        self.worker.data_updated.connect(self.on_data)
        self.worker.status_changed.connect(self.status_bar.setText)
        self.worker.start()

    def on_data(self, d: dict):
        self.top_bar.setText(
            f"GPS: {d['lat']}, {d['lon']}  |  HDG: {d['hdg']:.1f}°  |  "
            f"SPD: {d['spd']:.1f} kts  |  TEMP: {d['temp']:.1f}°C  |  DEPTH: {d['depth']:.1f} m"
        )
        self.canvas.update_data(d)

    def closeEvent(self, event):
        self.worker.stop()
        self.worker.wait(1000)
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = TrawlDisplayWindow()
    win.show()
    sys.exit(app.exec())