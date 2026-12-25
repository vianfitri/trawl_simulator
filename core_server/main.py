import asyncio
import json
import socket
import time
from state import SimState
from physics.stability import update_stability
from physics.trawl_dynamics import update_trawl_dynamics
from protocols.nmea_builder import build_nmea_batch

state = SimState()
next_fish_id = max((f.get("id", 0) for f in state.fish_schools), default=0) + 1

# Event global untuk menghentikan semua loop secara aman
shutdown_event = asyncio.Event()

# Daftar klien TCP terhubung
nmea_clients = set()
sensor_clients = set()

# Socket UDP untuk Unity3D
unity_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
UNITY_ADDR = ("127.0.0.1", 5005)


async def physics_loop():
    last_time = time.time()
    while not shutdown_event.is_set():
        now = time.time()
        dt = now - last_time
        last_time = now

        update_trawl_dynamics(state, dt)
        update_stability(state, dt)
        state.timestamp = now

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
        try:
            unity_sock.sendto(unity_payload, UNITY_ADDR)
        except OSError:
            pass

        try:
            await asyncio.wait_for(shutdown_event.wait(), timeout=0.05)
        except asyncio.TimeoutError:
            pass


async def broadcast_loop():
    while not shutdown_event.is_set():
        nmea_msg = build_nmea_batch(state).encode("ascii")
        for writer in list(nmea_clients):
            try:
                writer.write(nmea_msg)
                await writer.drain()
            except Exception:
                nmea_clients.discard(writer)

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

        try:
            await asyncio.wait_for(shutdown_event.wait(), timeout=0.5)
        except asyncio.TimeoutError:
            pass


async def handle_nmea_client(reader, writer):
    nmea_clients.add(writer)
    try:
        while not shutdown_event.is_set():
            data = await reader.read(1024)
            if not data:
                break
    except asyncio.CancelledError:
        pass
    finally:
        nmea_clients.discard(writer)
        writer.close()


async def handle_sensor_client(reader, writer):
    sensor_clients.add(writer)
    try:
        while not shutdown_event.is_set():
            data = await reader.read(1024)
            if not data:
                break
    except asyncio.CancelledError:
        pass
    finally:
        sensor_clients.discard(writer)
        writer.close()


async def handle_control_client(reader, writer):
    """Menangani perintah JSON dari Instruktur & Winch Control (Port 5053)."""
    global next_fish_id
    try:
        while not shutdown_event.is_set():
            data = await reader.readline()
            if not data:
                break
            cmd = json.loads(data.decode("utf-8"))

            if cmd.get("shutdown"):
                writer.write(b'{"status":"shutting_down"}\n')
                await writer.drain()
                print("[SERVER] Perintah shutdown diterima dari klien.")
                shutdown_event.set()
                break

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

            if "add_fish_school" in cmd:
                fs = cmd["add_fish_school"]
                school = {
                    "id": next_fish_id,
                    "bearing": float(fs.get("bearing", 0.0)) % 360.0,
                    "range": max(5.0, float(fs.get("range", 150.0))),
                    "depth": max(1.0, float(fs.get("depth", 50.0))),
                    "density": max(0.1, min(1.0, float(fs.get("density", 0.8)))),
                }
                state.fish_schools.append(school)
                next_fish_id += 1
                writer.write((json.dumps({"status": "ok", "added": school}) + "\n").encode("utf-8"))
                await writer.drain()
                continue

            if "remove_fish_school" in cmd:
                target_id = int(cmd["remove_fish_school"])
                state.fish_schools = [f for f in state.fish_schools if f.get("id") != target_id]

            if cmd.get("clear_fish_schools"):
                state.fish_schools.clear()

            if cmd.get("get_fish_schools"):
                writer.write(
                    (json.dumps({"status": "ok", "fish_schools": state.fish_schools}) + "\n").encode("utf-8")
                )
                await writer.drain()
                continue

            writer.write(b'{"status":"ok"}\n')
            await writer.drain()
    except (asyncio.CancelledError, Exception):
        pass
    finally:
        writer.close()


async def cleanup(servers):
    """Menutup semua socket server, klien aktif, dan socket UDP dengan aman."""
    print("[SERVER] Menutup koneksi klien & server...")
    for w in list(nmea_clients) + list(sensor_clients):
        try:
            w.close()
            await w.wait_closed()
        except Exception:
            pass
    nmea_clients.clear()
    sensor_clients.clear()

    for srv in servers:
        srv.close()
        await srv.wait_closed()

    unity_sock.close()
    print("[SERVER] Server berhenti dengan aman.")


async def main():
    srv_nmea = await asyncio.start_server(handle_nmea_client, "0.0.0.0", 5050)
    srv_sensor = await asyncio.start_server(handle_sensor_client, "0.0.0.0", 5051)
    srv_ctrl = await asyncio.start_server(handle_control_client, "0.0.0.0", 5053)
    servers = [srv_nmea, srv_sensor, srv_ctrl]

    print("Core Server berjalan: UDP->5005(Unity), TCP 5050(NMEA), 5051(Sonar/FF), 5053(Ctrl)")
    print("Tekan Ctrl+C atau kirim perintah {'shutdown': true} ke port 5053 untuk berhenti.")

    task_physics = asyncio.create_task(physics_loop())
    task_broadcast = asyncio.create_task(broadcast_loop())

    try:
        await shutdown_event.wait()
    finally:
        task_physics.cancel()
        task_broadcast.cancel()
        await asyncio.gather(task_physics, task_broadcast, return_exceptions=True)
        await cleanup(servers)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[SERVER] Dihentikan oleh pengguna (Ctrl+C).")