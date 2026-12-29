import argparse
import os
import socket

from app import create_app

app = create_app()


def _detect_local_ip() -> str:
    """Best-effort detection of the local LAN IP address for demo convenience."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the SmartLink local web server.")
    parser.add_argument(
        "--host",
        default=os.environ.get("SMARTLINK_HOST", "0.0.0.0"),
        help="Interface to bind (default: 0.0.0.0 for localhost + LAN IP access).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("SMARTLINK_PORT", 5000)),
        help="Port to listen on (default: 5000).",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        default=os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes"),
        help="Enable Flask debug mode.",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("  SmartLink – URL Shortener & Link Analytics System")
    print(f"  Local URL : http://127.0.0.1:{args.port}")
    if args.host == "0.0.0.0":
        lan_ip = _detect_local_ip()
        print(f"  LAN Demo  : http://{lan_ip}:{args.port}")
        print("  Tip: Set Base URL in Settings to your LAN URL so QR codes")
        print("       and copied links are reachable from mobile devices.")
    print("=" * 60)

    app.run(host=args.host, port=args.port, debug=args.debug)
