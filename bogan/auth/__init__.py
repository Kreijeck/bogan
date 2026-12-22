import hmac

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

import bogan.config as cfg
from bogan.db.models import User, db
from bogan.utils import Logger

# Add Logging
logger = Logger().setup_logger(__file__)


auth = Blueprint("auth", __name__, url_prefix="/auth", template_folder="templates")

@auth.route("/login")
def login():
    logger.info("LOGIN wird aufgerufen")
    return render_template("login.html")


@auth.route("/login", methods=["POST"])
def login_post():
    logger.info("Login wird aufgerufen")
    name = request.form.get("name")
    password = request.form.get("password")
    remember = bool(request.form.get("remember"))
    
    # Validiere Eingaben
    if not name or not password:
        flash("Name und Passwort sind erforderlich.", "error")
        return redirect(url_for("auth.login"))
    
    user = User.query.filter_by(name=name).first()

    # check if the user exist and check the password
    if not user or not check_password_hash(user.password, password):
        logger.info("User existiert nicht oder Passwort ist falsch")
        flash("Ungültiger Name oder Passwort.", "error")
        return redirect(url_for("auth.login"))

    # Wenn dieser Check erfolgt ist, wurden die korrekten Credentials verwendet
    login_user(user, remember=remember)
    flash(f"Willkommen zurück, {name}!", "success")

    return redirect(url_for("main.profile"))


@auth.route("/signup")
def signup():
    return render_template("signup.html")


@auth.route("/signup", methods=["POST"])
def signup_post():
    email = request.form.get("email")  # Email ist jetzt optional
    name = request.form.get("name")
    password = request.form.get("password")
    signup_secret = request.form.get("signup_secret")

    # Validiere Eingaben
    if not name or not password:
        flash("Name und Passwort sind erforderlich.", "error")
        return redirect(url_for("auth.signup"))

    # Überprüfe Sign-up Secret (zeitkonstanter Vergleich gegen Timing-Angriffe)
    if not hmac.compare_digest((signup_secret or "").encode(), cfg.SIGNUP_SECRET.encode()):
        logger.warning(f"Ungültiges Sign-up Secret für Nutzer {name}")
        flash("Ungültiger Sign-Up Code. Bitte wende dich an den Administrator.", "error")
        return redirect(url_for("auth.signup"))

    # Überprüft ob Name bereits vergeben ist (Name ist jetzt der eindeutige Identifier)
    user = User.query.filter_by(name=name).first()

    # Wenn Name schon vorhanden, reset to basic
    if user:
        logger.info(f"Name {name} already exists!")
        flash(f"Der Name '{name}' ist bereits vergeben. Bitte wähle einen anderen Namen.", "error")
        return redirect(url_for("auth.signup"))

    try:
        # Erstelle neuen Benutzer (Email kann None/leer sein)
        new_user = User(
            email=email if email else None, 
            name=name, 
            password=generate_password_hash(password)
        )
        db.session.add(new_user)
        db.session.commit()

        logger.info(f"Neuer Nutzer erstellt: {name}")
        flash(f"Account für '{name}' wurde erfolgreich erstellt! Du kannst dich jetzt anmelden.", "success")
        return redirect(url_for("auth.login"))
    
    except Exception:
        logger.exception(f"Fehler beim Erstellen des Nutzers {name}")
        db.session.rollback()
        flash("Ein Fehler ist aufgetreten. Bitte versuche es erneut.", "error")
        return redirect(url_for("auth.signup"))


@auth.route("/logout")
@login_required
def logout():

    logout_user()
    return redirect(url_for("main.index"))
