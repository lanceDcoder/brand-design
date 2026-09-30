"""Entrypoint script to start the standalone Flask API server."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app

if __name__ == "__main__":
    app = create_app()
    port = int(os.getenv("FLASK_PORT", "5050"))
    app.run(host="0.0.0.0", port=port, debug=False)
