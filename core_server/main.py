import asyncio
import json
import socket
import time
from state import SimState
from physics.stability import update_stability
from physics.trawl_dynamics import update_trawl_dynamics
from protocols.nmea_builder import build_nmea_batch

state = SimState()

# Daftar klien TCP terhubung
nmea_clients = set()
sensor_clients = set()

# Socket UDP untuk Unity3D
unity_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
UNITY_ADDR = ("127.0.0.1", 5005)

async def physics_loop():
    last_time = time.time()
    while True:
        now = time.time()
        dt = now - last_time
        last_time = now

        # Update fisika
        update_trawl_dynamics(state, dt)
        update_stability(state, dt)
        state.timestamp = now

        # Kirim UDP ke Unity3D (20 Hz)
        unity_payload = json.dumps({
            "roll": state.vessel.roll,
            "pitch": state.vessel.pitch,
            "heave": state.vessel.heave,
            "heading": state.vessel.heading,
            "speed": state.vessel.speed_knots,
            "warp_port": state.winch.warp_port_len,
            "warp_stbd": state.winch.warp_stbd_len,
            "wave_height": state.env.wave_height
        }).encode("utf-8")
        unity_sock.sendto(unity_payload, UNITY_ADDR)

        await asyncio.sleep(0.05)  # 20 Hz

async def broadcast_loop():
    while True:
        # Kirim NMEA 0183 ke Fishing Gear Monitor
        nmea_msg = build_nmea_batch(state).encode("ascii")
        for writer in list(nmea_clients):
            try:
                writer.write(nmea_msg)
                await writer.drain()
            except Exception:
                nmea_clients.discard(writer)

        # Kirim JSON ke Fish Finder & Omni Sonar
        sensor_payload = (json.dumps({
            "depth": state.env.water_depth,
            "headrope_depth": state.trawl.headrope_depth,
            "door_spread": state.trawl.door_spread,
            "fish_schools": state.fish_schools
        }) + "\n").encode("utf-8")
        for writer in list(sensor_clients):
            try:
                writer.write(sensor_payload)
                await writer.drain()
            except Exception:
                sensor_clients.discard(writer)

        await asyncio.sleep(0.5)  # 2 Hz untuk instrumen

async def handle_nmea_client(reader, writer):
    nmea_clients.add(writer)
    try:
        while await reader.read(1024):
            pass
    finally:
        nmea_clients.discard(writer)
        writer.close()

async def handle_sensor_client(reader, writer):
    sensor_clients.add(writer)
    try:
        while await reader.read(1024):
            pass
    finally:
        sensor_clients.discard(writer)
        writer.close()

async def handle_control_client(reader, writer):
    """Menangani perintah JSON dari Instruktur & Winch Control (Port 5053)."""
    try:
        while True:
            data = await reader.readline()
            if not data:
                break
            cmd = json.loads(data.decode("utf-8"))
            if "wave_height" in cmd:
                state.env.wave_height = float(cmd["wave_height"])
            if "speed_knots" in cmd:
                state.vessel.speed_knots = float(cmd["speed_knots"])
            if "winch_port_cmd" in cmd:
                state.winch.warp_port_cmd = float(cmd["winch_port_cmd"])
            if "winch_stbd_cmd" in cmd:
                state.winch.warp_stbd_cmd = float(cmd["winch_stbd_cmd"])
            if "brake_port" in cmd:
                state.winch.brake_port = bool(cmd["brake_port"])
            if "brake_stbd" in cmd:
                state.winch.brake_stbd = bool(cmd["brake_stbd"])
            writer.write(b'{"status":"ok"}\n')
            await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()

async def main():
    srv_nmea = await asyncio.start_server(handle_nmea_client, "0.0.0.0", 5050)
    srv_sensor = await asyncio.start_server(handle_sensor_client, "0.0.0.0", 5051)
    srv_ctrl = await asyncio.start_server(handle_control_client, "0.0.0.0", 5053)
    print("Core Server berjalan: UDP->5005(Unity), TCP 5050(NMEA), 5051(Sonar/FF), 5053(Ctrl)")

    await asyncio.gather(
        physics_loop(),
        broadcast_loop(),
        srv_nmea.serve_forever(),
        srv_sensor.serve_forever(),
        srv_ctrl.serve_forever()
    )

if __name__ == "__main__":
    asyncio.run(main())