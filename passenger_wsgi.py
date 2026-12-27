"""WSGI entry point for shared hosting (cPanel "Setup Python App" / Phusion Passenger).

Passenger speaks WSGI, FastAPI speaks ASGI; a2wsgi bridges the two.
Point the cPanel app's "Application startup file" at this file and
"Application Entry point" at `application`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from a2wsgi import ASGIMiddleware  # noqa: E402

from app import db  # noqa: E402
from app.main import app as asgi_app  # noqa: E402

# a2wsgi does not run ASGI lifespan events, so create/migrate the database here.
db.init()

application = ASGIMiddleware(asgi_app)
