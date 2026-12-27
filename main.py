"""Entry point: `python main.py` starts the server (API + built frontend).

    python main.py                   start the server
    python main.py --reset-password  forget the password set in the dashboard,
                                     so ADMIN_PASSWORD (or the generated one) works again
"""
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

    uvicorn.run(
        "app.main:app",
        host=config.HOST,
        port=config.PORT,
        proxy_headers=True,
        forwarded_allow_ips="*",
        server_header=False,  # don't advertise the server software in responses
    )
