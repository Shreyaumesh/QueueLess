from flask import Flask
from config import Config
from database.db import close_db, ensure_db_initialized
from database.hospital_db import close_op_db, ensure_op_db_initialized
from routes.auth import auth_bp
from routes.auth_utils import current_user
from routes.dashboard import dashboard_bp
from routes.users import users_bp
from routes.services import services_bp
from routes.counters import counters_bp
from routes.tokens import tokens_bp
from routes.queue import queue_bp
from routes.appointments import appointments_bp
from routes.reports import reports_bp
from routes.feedback import feedback_bp
from routes.notifications import notifications_bp
from routes.dblab import dblab_bp
from routes.op_auth import op_auth_bp
from routes.op_auth_utils import get_op_csrf_token
from routes.hospital_admin import hospital_bp
from routes.patient_portal import patient_bp


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    ensure_db_initialized()
    ensure_op_db_initialized()
    app.teardown_appcontext(close_db)
    app.teardown_appcontext(close_op_db)

    @app.context_processor
    def inject_user():
        return {
            "current_user": current_user(),
            "get_op_csrf_token": get_op_csrf_token,
        }

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(services_bp)
    app.register_blueprint(counters_bp)
    app.register_blueprint(tokens_bp)
    app.register_blueprint(queue_bp)
    app.register_blueprint(appointments_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(feedback_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(dblab_bp)
    app.register_blueprint(op_auth_bp)
    app.register_blueprint(hospital_bp)
    app.register_blueprint(patient_bp)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5050)
