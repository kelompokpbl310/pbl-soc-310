"""Application Entry Point"""

import os

from app import create_app

app = create_app()

if __name__ == '__main__':
    app.run(
        debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true',
        host='0.0.0.0',  # nosemgrep: python.flask.security.audit.app-run-param-config.avoid_app_run_with_bad_host
        port=5000,
    )
