import json, math, socket, sys
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox

class SensorClientThread(QThread):
    data_updated = Signal(dict)

    def __init__(self, host="127.0.0.1", port=5051):
        super().__init__()
        self.host = host
        self.port = port
        self._running = True

    def run(self):
        try:
            sock = socket.create_connection((self.host, self.port), timeout=5)
            f = sock.makefile("r", encoding="utf-8")
            for line in f:
                if not self._running:
                    break
                self.data_updated.emit(json.loads(line))
        except Exception:
            pass

    def stop(self):
        self._running = False


class OmniSonarCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.max_range = 300.0
        self.sweep_angle = 0.0
        self.data = {"depth": 120.0, "door_spread": 45.0, "headrope_depth": 65.0, "fish_schools": []}
        self.setMinimumSize(460, 460)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(40)

    def _tick(self):
        self.sweep_angle = (self.sweep_angle + 4.0) % 360.0
        self.update()

    def update_data(self, d: dict):
        self.data = d

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        radius = min(w, h) * 0.44

        # Dark Maroon Background (ala Furuno/Simrad)
        p.fillRect(self.rect(), QColor("#240508"))

        # Range Rings
        p.setPen(QPen(QColor("#5e1c24"), 1))
        for i in range(1, 5):
            r = radius * (i / 4.0)
            p.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))

        # Crosshair
        p.drawLine(int(cx - radius), int(cy), int(cx + radius), int(cy))
        p.drawLine(int(cx), int(cy - radius), int(cx), int(cy + radius))

        # Posisi Jaring (belakang kapal / 180°)
        trawl_dist_px = (self.data.get("door_spread", 45.0) / self.max_range) * radius * 2.2
        p.setPen(QPen(QColor("#ff9f43"), 2, Qt.DashLine))
        p.drawLine(int(cx - trawl_dist_px * 0.4), int(cy + 45), int(cx + trawl_dist_px * 0.4), int(cy + 45))

        # Fish Schools
        p.setFont(QFont("Consolas", 8))
        for fish in self.data.get("fish_schools", []):
            brg_rad = math.radians(fish["bearing"] - 90.0)
            dist_px = min(radius, (fish["range"] / self.max_range) * radius)
            fx = cx + math.cos(brg_rad) * dist_px
            fy = cy + math.sin(brg_rad) * dist_px
            density = fish.get("density", 0.5)
            size = int(10 + density * 24)

            p.setBrush(QBrush(QColor(255, 60, 40, int(120 + density * 120))))
            p.setPen(Qt.NoPen)
            p.drawEllipse(int(fx - size / 2), int(fy - size / 2), size, size)

            p.setPen(QColor("#ffe5e9"))
            p.drawText(int(fx + size / 2 + 4), int(fy + 4), f"F{fish.get('id', '?')} {fish.get('depth', 0):.0f}m")

        # Garis Sweep
        sw_rad = math.radians(self.sweep_angle - 90.0)
        p.setPen(QPen(QColor(255, 220, 120, 180), 2))
        p.drawLine(int(cx), int(cy), int(cx + math.cos(sw_rad) * radius), int(cy + math.sin(sw_rad) * radius))

        # Kapal di tengah
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(int(cx - 4), int(cy - 4), 8, 8)

        # Info Sudut & Jarak
        p.setFont(QFont("Consolas", 10))
        p.setPen(QColor("#ffccd5"))
        p.drawText(14, 24, f"RANGE: {int(self.max_range)} m")
        p.drawText(14, 42, f"DEPTH: {self.data.get('depth', 0):.1f} m")


class OmniSonarWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Omni Sonar 360°")
        self.resize(520, 560)
        self.setStyleSheet("background-color: #160305; color: #ffccd5;")

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Mode:"))
        self.preset = QComboBox()
        self.preset.addItems(["Pelagic Deep Water", "Shallow Coastal", "Trawl Approach"])
        self.preset.currentTextChanged.connect(self.apply_preset)
        top.addWidget(self.preset)
        top.addStretch()
        layout.addLayout(top)

        self.canvas = OmniSonarCanvas()
        layout.addWidget(self.canvas, 1)

        self.worker = SensorClientThread()
        self.worker.data_updated.connect(self.canvas.update_data)
        self.worker.start()

    def apply_preset(self, name: str):
        if name == "Pelagic Deep Water":
            self.canvas.max_range = 400.0
        elif name == "Shallow Coastal":
            self.canvas.max_range = 180.0
        else:
            self.canvas.max_range = 120.0

    def closeEvent(self, event):
        self.worker.stop()
        self.worker.wait(1000)
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = OmniSonarWindow()
    win.show()
    sys.exit(app.exec())