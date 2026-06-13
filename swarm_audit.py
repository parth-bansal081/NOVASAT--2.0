import hashlib
import hmac
import json
import socket
import time

LISTEN_IP = "0.0.0.0"
LISTEN_PORT = 4210
SECRET_KEY = "NOVASAT_STEALTH_2026_SECRET"
SUMMARY_INTERVAL_SEC = 2.0
DEAD_TIMEOUT_SEC = 4.0


def _bold(text: str) -> str:
    # ANSI bold for terminals that support it.
    return f"\033[1m{text}\033[0m"


def _verify_hmac(payload_json: str, signature: str) -> bool:
    expected = hmac.new(
        SECRET_KEY.encode("utf-8"), payload_json.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature.lower())


def _extract_node_id(packet: dict, header_uuid: str = "") -> str:
    node_id = packet.get("node_id", packet.get("id", "UNKNOWN"))
    if node_id in (None, "", 0, "0") and header_uuid:
        node_id = header_uuid
    return str(node_id)


def _print_summary(active_nodes: dict) -> None:
    now = time.time()
    print("\n=== SWARM AUDIT SUMMARY ===")
    print("Node ID | IP Address | Total Packets | Status")
    print("-" * 56)

    if not active_nodes:
        print("(no authenticated nodes observed yet)")
        return

    for node_id in sorted(active_nodes.keys(), key=str):
        row = active_nodes[node_id]
        status = "ACTIVE" if (now - row["last_seen"]) <= DEAD_TIMEOUT_SEC else "DEAD"
        print(f"{node_id} | {row['ip']} | {row['packet_count']} | {status}")


def run_swarm_audit() -> None:
    active_nodes = {}

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((LISTEN_IP, LISTEN_PORT))
    sock.settimeout(0.5)

    print("=== NOVASAT SWARM AUDIT ===")
    print(f"Listening on {LISTEN_IP}:{LISTEN_PORT}")
    print("Expecting secure packet format: UUID|JSON|HMAC")

    next_summary = time.time() + SUMMARY_INTERVAL_SEC

    try:
        while True:
            now = time.time()

            if now >= next_summary:
                _print_summary(active_nodes)
                next_summary = now + SUMMARY_INTERVAL_SEC

            try:
                data, addr = sock.recvfrom(8192)
            except socket.timeout:
                continue

            source_ip = addr[0]
            raw_msg = data.decode("utf-8", errors="ignore").strip()
            if not raw_msg:
                continue

            packet = None
            header_uuid = ""

            # Secure format: UUID|JSON|HMAC
            if "|" in raw_msg:
                parts = raw_msg.split("|", 2)
                if len(parts) != 3:
                    print(_bold(f"!!! UNAUTHORIZED DATA DETECTED FROM {source_ip} !!!"))
                    continue

                header_uuid, payload_json, signature = parts

                if not signature or not _verify_hmac(payload_json, signature):
                    print(_bold(f"!!! UNAUTHORIZED DATA DETECTED FROM {source_ip} !!!"))
                    continue

                try:
                    packet = json.loads(payload_json)
                except json.JSONDecodeError:
                    print(_bold(f"!!! UNAUTHORIZED DATA DETECTED FROM {source_ip} !!!"))
                    continue
            else:
                # Unsiged/legacy JSON packet is valid JSON but unauthorized per audit rule.
                try:
                    json.loads(raw_msg)
                except json.JSONDecodeError:
                    continue
                print(_bold(f"!!! UNAUTHORIZED DATA DETECTED FROM {source_ip} !!!"))
                continue

            node_id = _extract_node_id(packet, header_uuid)
            node_row = active_nodes.setdefault(
                node_id,
                {
                    "ip": source_ip,
                    "last_seen": now,
                    "packet_count": 0,
                },
            )

            node_row["ip"] = source_ip
            node_row["last_seen"] = now
            node_row["packet_count"] += 1

    except KeyboardInterrupt:
        print("\nSwarm audit stopped.")
    finally:
        sock.close()


if __name__ == "__main__":
    run_swarm_audit()
