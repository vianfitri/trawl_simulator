import json
import socket
import time

def verify_nmea_checksum(sentence: str) -> bool:
    if not sentence.startswith("$") or "*" not in sentence:
        return False
    body, csum_hex = sentence[1:].split("*", 1)
    calc = 0
    for ch in body:
        calc ^= ord(ch)
    return f"{calc:02X}" == csum_hex.strip().upper()

def test_udp_unity():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(2.0)
    sock.bind(("127.0.0.1", 5005))
    try:
        data, _ = sock.recvfrom(2048)
        payload = json.loads(data.decode("utf-8"))
        assert "roll" in payload and "warp_port" in payload
        print(f"[PASS] UDP Unity (5005): roll={payload['roll']}, warp_p={payload['warp_port']:.1f}m")
    except Exception as e:
        print(f"[FAIL] UDP Unity (5005): {e}")
    finally:
        sock.close()

def test_tcp_nmea():
    try:
        sock = socket.create_connection(("127.0.0.1", 5050), timeout=2.0)
        raw = sock.recv(2048).decode("ascii", errors="ignore")
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        valid = all(verify_nmea_checksum(ln) for ln in lines)
        print(f"[{'PASS' if valid and lines else 'FAIL'}] TCP NMEA (5050): {len(lines)} kalimat, checksum valid={valid}")
        sock.close()
    except Exception as e:
        print(f"[FAIL] TCP NMEA (5050): {e}")

def test_tcp_sensor():
    try:
        sock = socket.create_connection(("127.0.0.1", 5051), timeout=2.0)
        line = sock.makefile("r", encoding="utf-8").readline()
        data = json.loads(line)
        print(f"[PASS] TCP Sensor (5051): depth={data['depth']}m, schools={len(data['fish_schools'])}")
        sock.close()
    except Exception as e:
        print(f"[FAIL] TCP Sensor (5051): {e}")

def test_tcp_control():
    try:
        sock = socket.create_connection(("127.0.0.1", 5053), timeout=2.0)
        sock.sendall(b'{"speed_knots": 4.0}\n')
        resp = sock.recv(1024).decode("utf-8").strip()
        assert "ok" in resp
        print(f"[PASS] TCP Control (5053): respon={resp}")
        sock.close()
    except Exception as e:
        print(f"[FAIL] TCP Control (5053): {e}")

if __name__ == "__main__":
    print("=== Memulai Pengujian Core Server ===")
    test_udp_unity()
    test_tcp_nmea()
    test_tcp_sensor()
    test_tcp_control()
    print("=== Selesai ===")