import json, socket, sys
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QPushButton, QCheckBox
)

class WinchControl(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Winch Control Console (Port / Starboard)")
        self.resize(420, 200)
        self.sock = socket.create_connection(("127.0.0.1", 5053))

        root = QVBoxLayout(self)
        cols = QHBoxLayout()

        # Kolom Port (Kiri)
        cols.addWidget(self._build_winch_group("PORT WINCH (Kiri)", "winch_port_cmd", "brake_port"))
        # Kolom Starboard (Kanan)
        cols.addWidget(self._build_winch_group("STARBOARD WINCH (Kanan)", "winch_stbd_cmd", "brake_stbd"))
        root.addLayout(cols)

        # Kontrol Cepat
        btn_stop_all = QPushButton("STOP ALL WINCHES")
        btn_stop_all.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; padding: 6px;")
        btn_stop_all.clicked.connect(lambda: self.send({"winch_port_cmd": 0.0, "winch_stbd_cmd": 0.0}))
        root.addWidget(btn_stop_all)

    def _build_winch_group(self, title: str, cmd_key: str, brake_key: str) -> QGroupBox:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)

        btn_haul = QPushButton("HAUL (Tarik)")
        btn_stop = QPushButton("STOP")
        btn_shoot = QPushButton("SHOOT (Ulur)")
        chk_brake = QCheckBox("Brake Engaged")

        btn_haul.clicked.connect(lambda: self.send({cmd_key: -1.0}))
        btn_stop.clicked.connect(lambda: self.send({cmd_key: 0.0}))
        btn_shoot.clicked.connect(lambda: self.send({cmd_key: 1.0}))
        chk_brake.toggled.connect(lambda checked: self.send({brake_key: checked}))

        for w in (btn_haul, btn_stop, btn_shoot, chk_brake):
            layout.addWidget(w)
        return box

    def send(self, payload: dict):
        self.sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = WinchControl()
    win.show()
    sys.exit(app.exec())