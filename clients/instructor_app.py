import json
import socket
import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QSlider, QGroupBox, QDoubleSpinBox, QPushButton, QListWidget
)


class InstructorApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Instructor Station - Trawl Simulator")
        self.resize(420, 520)
        self.setStyleSheet("""
            QWidget { background-color: #0b121a; color: #e2e8f0; font-size: 12px; }
            QGroupBox { border: 1px solid #263547; border-radius: 6px; margin-top: 8px; padding: 10px; font-weight: bold; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #4ea8de; }
            QPushButton { background-color: #1e3a5f; border: 1px solid #35608f; border-radius: 4px; padding: 6px 10px; }
            QPushButton:hover { background-color: #294e7d; }
            QDoubleSpinBox, QListWidget { background-color: #111822; border: 1px solid #263547; border-radius: 4px; padding: 4px; }
        """)

        self.sock = socket.create_connection(("127.0.0.1", 5053))
        self.sock_file = self.sock.makefile("r", encoding="utf-8")

        layout = QVBoxLayout(self)

        # --- Environment & Vessel ---
        env_group = QGroupBox("Environment & Vessel")
        env_layout = QVBoxLayout(env_group)

        self.lbl_wave = QLabel("Wave Height: 1.5 m")
        self.sld_wave = QSlider(Qt.Horizontal)
        self.sld_wave.setRange(0, 60)
        self.sld_wave.setValue(15)
        self.sld_wave.valueChanged.connect(self.send_wave)

        self.lbl_spd = QLabel("Vessel Speed: 3.5 kts")
        self.sld_spd = QSlider(Qt.Horizontal)
        self.sld_spd.setRange(0, 100)
        self.sld_spd.setValue(35)
        self.sld_spd.valueChanged.connect(self.send_speed)

        env_layout.addWidget(self.lbl_wave)
        env_layout.addWidget(self.sld_wave)
        env_layout.addWidget(self.lbl_spd)
        env_layout.addWidget(self.sld_spd)
        layout.addWidget(env_group)

        # --- Fish School Manager ---
        fish_group = QGroupBox("Fish School Manager (Omni Sonar)")
        fish_layout = QVBoxLayout(fish_group)

        form = QFormLayout()
        self.spin_bearing = QDoubleSpinBox()
        self.spin_bearing.setRange(0.0, 359.9)
        self.spin_bearing.setSuffix(" °")
        self.spin_bearing.setValue(120.0)

        self.spin_range = QDoubleSpinBox()
        self.spin_range.setRange(10.0, 600.0)
        self.spin_range.setSuffix(" m")
        self.spin_range.setValue(150.0)

        self.spin_depth = QDoubleSpinBox()
        self.spin_depth.setRange(5.0, 300.0)
        self.spin_depth.setSuffix(" m")
        self.spin_depth.setValue(55.0)

        self.spin_density = QDoubleSpinBox()
        self.spin_density.setRange(10.0, 100.0)
        self.spin_density.setSuffix(" %")
        self.spin_density.setValue(75.0)

        form.addRow("Bearing (Sudut):", self.spin_bearing)
        form.addRow("Range (Jarak):", self.spin_range)
        form.addRow("Depth (Kedalaman):", self.spin_depth)
        form.addRow("Quantity / Density:", self.spin_density)
        fish_layout.addLayout(form)

        btn_row = QHBoxLayout()
        self.btn_add_fish = QPushButton("Add Fish School")
        self.btn_add_fish.clicked.connect(self.add_fish_school)
        self.btn_del_fish = QPushButton("Remove Selected")
        self.btn_del_fish.clicked.connect(self.remove_selected_fish)
        self.btn_clear_fish = QPushButton("Clear All")
        self.btn_clear_fish.clicked.connect(self.clear_fish_schools)
        self.btn_refresh_fish = QPushButton("Refresh")
        self.btn_refresh_fish.clicked.connect(self.sync_fish_schools)

        btn_row.addWidget(self.btn_add_fish)
        btn_row.addWidget(self.btn_del_fish)
        btn_row.addWidget(self.btn_clear_fish)
        btn_row.addWidget(self.btn_refresh_fish)
        fish_layout.addLayout(btn_row)

        self.fish_list = QListWidget()
        fish_layout.addWidget(self.fish_list)

        layout.addWidget(fish_group)
        self.btn_stop_server = QPushButton("Stop Core Server")
        self.btn_stop_server.setStyleSheet(
            "background-color: #7f1d1d; border: 1px solid #ef4444; color: #fecaca; font-weight: bold;"
        )
        self.btn_stop_server.clicked.connect(self.stop_server)
        layout.addWidget(self.btn_stop_server)
        self.sync_fish_schools()

    def send_cmd(self, payload: dict) -> dict:
        self.sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        line = self.sock_file.readline()
        return json.loads(line) if line else {}

    def send_wave(self, val):
        h = val / 10.0
        self.lbl_wave.setText(f"Wave Height: {h:.1f} m")
        self.send_cmd({"wave_height": h})

    def send_speed(self, val):
        s = val / 10.0
        self.lbl_spd.setText(f"Vessel Speed: {s:.1f} kts")
        self.send_cmd({"speed_knots": s})

    def _append_fish_item(self, fs: dict):
        text = (
            f"ID #{fs['id']} | Brg: {fs['bearing']:.0f}° | "
            f"Rng: {fs['range']:.0f}m | Dep: {fs['depth']:.0f}m | "
            f"Qty: {fs['density'] * 100:.0f}%"
        )
        self.fish_list.addItem(text)
        self.fish_list.item(self.fish_list.count() - 1).setData(Qt.UserRole, fs["id"])

    def sync_fish_schools(self):
        resp = self.send_cmd({"get_fish_schools": True})
        self.fish_list.clear()
        for fs in resp.get("fish_schools", []):
            self._append_fish_item(fs)

    def add_fish_school(self):
        payload = {
            "add_fish_school": {
                "bearing": self.spin_bearing.value(),
                "range": self.spin_range.value(),
                "depth": self.spin_depth.value(),
                "density": self.spin_density.value() / 100.0,
            }
        }
        resp = self.send_cmd(payload)
        added = resp.get("added")
        if added:
            self._append_fish_item(added)
            text = (
                f"ID #{added['id']} | Brg: {added['bearing']:.0f}° | "
                f"Rng: {added['range']:.0f}m | Dep: {added['depth']:.0f}m | "
                f"Qty: {added['density'] * 100:.0f}%"
            )
            self.fish_list.addItem(text)
            self.fish_list.item(self.fish_list.count() - 1).setData(Qt.UserRole, added["id"])

    def remove_selected_fish(self):
        item = self.fish_list.currentItem()
        if not item:
            return
        fish_id = item.data(Qt.UserRole)
        self.send_cmd({"remove_fish_school": fish_id})
        self.fish_list.takeItem(self.fish_list.row(item))

    def clear_fish_schools(self):
        self.send_cmd({"clear_fish_schools": True})
        self.fish_list.clear()

    def closeEvent(self, event):
        try:
            self.sock_file.close()
            self.sock.close()
        except Exception:
            pass
        event.accept()

    def stop_server(self):
        try:
            self.send_cmd({"shutdown": True})
            self.btn_stop_server.setEnabled(False)
            self.btn_stop_server.setText("Server Stopped")
        except Exception:
            pass


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = InstructorApp()
    win.show()
    sys.exit(app.exec())