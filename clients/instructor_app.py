import json, socket, sys
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QSlider
from PySide6.QtCore import Qt

class InstructorApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Instructor Station - Trawl Simulator")
        self.resize(360, 220)
        self.sock = socket.create_connection(("127.0.0.1", 5053))

        layout = QVBoxLayout(self)
        self.lbl_wave = QLabel("Wave Height: 1.5 m")
        self.sld_wave = QSlider(Qt.Horizontal)
        self.sld_wave.setRange(0, 60)  # 0.0 - 6.0 m
        self.sld_wave.setValue(15)
        self.sld_wave.valueChanged.connect(self.send_wave)

        self.lbl_spd = QLabel("Vessel Speed: 3.5 kts")
        self.sld_spd = QSlider(Qt.Horizontal)
        self.sld_spd.setRange(0, 100)  # 0.0 - 10.0 kts
        self.sld_spd.setValue(35)
        self.sld_spd.valueChanged.connect(self.send_speed)

        layout.addWidget(self.lbl_wave)
        layout.addWidget(self.sld_wave)
        layout.addWidget(self.lbl_spd)
        layout.addWidget(self.sld_spd)

    def send_cmd(self, payload: dict):
        self.sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))

    def send_wave(self, val):
        h = val / 10.0
        self.lbl_wave.setText(f"Wave Height: {h:.1f} m")
        self.send_cmd({"wave_height": h})

    def send_speed(self, val):
        s = val / 10.0
        self.lbl_spd.setText(f"Vessel Speed: {s:.1f} kts")
        self.send_cmd({"speed_knots": s})

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = InstructorApp()
    win.show()
    sys.exit(app.exec())