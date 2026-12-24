import json, socket, sys
from PySide6.QtWidgets import QApplication, QWidget, QHBoxLayout, QPushButton, QCheckBox

class WinchControl(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Winch Control Console")
        self.sock = socket.create_connection(("127.0.0.1", 5053))

        layout = QHBoxLayout(self)
        btn_haul = QPushButton("HAUL (Tarik)")
        btn_stop = QPushButton("STOP")
        btn_shoot = QPushButton("SHOOT (Ulur)")
        chk_brake = QCheckBox("Brake")

        btn_haul.clicked.connect(lambda: self.send({"winch_cmd": -1.0}))
        btn_stop.clicked.connect(lambda: self.send({"winch_cmd": 0.0}))
        btn_shoot.clicked.connect(lambda: self.send({"winch_cmd": 1.0}))
        chk_brake.toggled.connect(lambda checked: self.send({"brake": checked}))

        for w in (btn_haul, btn_stop, btn_shoot, chk_brake):
            layout.addWidget(w)

    def send(self, payload: dict):
        self.sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = WinchControl()
    win.show()
    sys.exit(app.exec())