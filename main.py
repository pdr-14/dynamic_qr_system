"""Entry point: `python main.py` starts the server (API + built frontend).

    python main.py                   start the server
    python main.py --reset-password  forget the password set in the dashboard,
                                     so ADMIN_PASSWORD (or the generated one) works again
"""
import socket
import sys

import uvicorn

from app import config

if __name__ == "__main__":
    if "--reset-password" in sys.argv:
        from app import auth, db

        db.init()
        auth.reset_password()
        source = "ADMIN_PASSWORD" if config.ADMIN_PASSWORD_FROM_ENV else f"the password in {config.DATA_DIR / '.admin_password'}"
        print(f"Dashboard password cleared. Sign in with {source}.")
        sys.exit(0)

    server = uvicorn.Server(uvicorn.Config(
        "app.main:app",
        host=config.HOST,
        port=config.PORT,
        proxy_headers=True,
        forwarded_allow_ips="*",
        server_header=False,  # don't advertise the server software in responses
    ))
    sockets = None
    if config.HOST == "127.0.0.1" and socket.has_ipv6:
        # Browsers resolve "localhost" to ::1 first. Listening only on 127.0.0.1 makes
        # every new connection wait for that attempt to fail (about 0.3 s on Windows),
        # so listen on both loopback addresses.
        try:
            v4 = socket.create_server(("127.0.0.1", config.PORT))
            try:
                v6 = socket.create_server(("::1", config.PORT), family=socket.AF_INET6)
                sockets = [v4, v6]
            except OSError:
                v4.close()
        except OSError:
            sockets = None
    if sockets:
        print(f"  Open http://localhost:{config.PORT} or http://127.0.0.1:{config.PORT}", flush=True)
    server.run(sockets=sockets)
