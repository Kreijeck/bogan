from flask import Flask, render_template
from flask_login import LoginManager, current_user
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect

import bogan.config as cfg

# Alias, damit der Name `db` nicht das Subpackage `bogan.db` überschreibt
from bogan.db.models import User
from bogan.db.models import db as database
from bogan.utils import (
    ensure_event_file,
    load_update_status,
    load_yaml,
    make_dir,
    update_status_problem,
)

csrf = CSRFProtect()


def create_app(config: dict | None = None):
    """Erstellt die Flask-App. `config` überschreibt Einstellungen (z.B. Test-Datenbank in den Tests)."""
    missing = [name for name in ("FLASK_SECRET_KEY", "SIGNUP_SECRET") if not getattr(cfg, name)]
    if missing:
        raise RuntimeError(f"Fehlende Umgebungsvariablen: {', '.join(missing)} (siehe .env_template)")

    app = Flask(__name__, static_folder="static")

    make_dir(app.instance_path)
    ensure_event_file(cfg.EVENT_YAML, cfg.EVENT_YAML_DEFAULT)

    # add migrate
    migrate = Migrate(app, database, directory=cfg.DB_MIGRATE_DIR) #noqa var needed for database migrations

    app.config["SECRET_KEY"] = cfg.FLASK_SECRET_KEY
    app.config["SQLALCHEMY_DATABASE_URI"] = cfg.DB2USE
    app.config["DEBUG"] = cfg.FLASK_DEBUG
    app.config["VERSION"] = cfg.BOGAN_VERSION
    if config:
        app.config.update(config)

    # init Database
    database.init_app(app)

    # CSRF-Schutz für alle POST-Formulare
    csrf.init_app(app)

    # Add Login Manager
    login_manager = LoginManager()
    login_manager.login_view = "auth.login"
    login_manager.init_app(app)

    # Load User wird benötigt um ...
    @login_manager.user_loader
    def load_user(user_id):
        # since the user_id is primary key, use it in the query
        return database.session.get(User, int(user_id))
    
    # global verfügbare Parameter
    @app.context_processor
    def inject_nav_parameter():
        events = load_yaml(cfg.EVENT_YAML)
        # Erstelle konsistente Event-Struktur für Navigation
        events_list = []
        for event_name, event_info in events.items():
            events_list.append({
                'name': event_name,
                'location': event_info.get('location', ''),
            })
        # Sortiere alphabetisch für konsistente Darstellung
        events_list.sort(key=lambda x: x['name'])
        return {"events": events_list}

    @app.context_processor
    def inject_update_warning():
        # Admins sehen Probleme mit dem täglichen DB-Update auf jeder Seite
        if not (current_user.is_authenticated and current_user.role == "admin"):
            return {}
        return {"update_problem": update_status_problem(load_update_status(cfg.UPDATE_STATUS_JSON))}

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", error_code=404, error_message="Seite nicht gefunden."), 404

    # add all blueprints
    # Alle /templates Ordner aus Blueprints sind verfügbar. Bei gleichem Namen, wird der erste Import genommen
    from .main import main as main_bp

    app.register_blueprint(main_bp)

    from .auth import auth as auth_bp

    app.register_blueprint(auth_bp)

    from .admin import admin as admin_bp

    app.register_blueprint(admin_bp)

    from .tools import tools as tools_bp

    app.register_blueprint(tools_bp)

    # with app.app_context():
        # # Delete Database
        # db.drop_all()
        # # Create Database
        # db.create_all()

    return app
