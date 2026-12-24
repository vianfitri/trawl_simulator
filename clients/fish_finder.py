import json, socket

def main():
    sock = socket.create_connection(("127.0.0.1", 5051))
    print("Terhubung ke Sensor Stream (Fish Finder / Omni Sonar)...")
    f = sock.makefile("r", encoding="utf-8")
    for line in f:
        data = json.loads(line)
        schools = len(data["fish_schools"])
        print(
            f"[SONAR/FF] Seabed: {data['depth']}m | Headrope: {data['headrope_depth']:.1f}m | "
            f"Spread: {data['door_spread']:.1f}m | Targets: {schools}"
        )

if __name__ == "__main__":
    main()