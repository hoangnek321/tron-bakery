"""Entry point for the integrated bakery demo."""
import os
import secrets
from datetime import datetime, timedelta

def local_secret(root):
    path = os.path.join(root, "data", ".secret")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "x") as file:
            file.write(secrets.token_hex(32))
        os.chmod(path, 0o600)
    except FileExistsError:
        pass
    with open(path) as file:
        return file.read().strip()

from flask import Flask, g, redirect, render_template, url_for, request
import sqlite3
import database
from constants import ROLE_LABELS, STATUS_LABELS


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(SECRET_KEY=os.environ.get('SECRET_KEY') or local_secret(app.root_path), DATABASE=os.environ.get('DATABASE_PATH') or os.path.join(app.root_path, 'data', 'tiembanh.db'))
    if test_config:
        app.config.update(test_config)
    os.makedirs(os.path.dirname(app.config['DATABASE']), exist_ok=True)
    app.config.update(PERMANENT_SESSION_LIFETIME=timedelta(minutes=30), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    database.init_app(app)
    import maintenance
    maintenance.init_app(app)
    import auth
    from modules import f01_customers, f02_orders, f04_schedule, f03_edit_cancel, f05_reports
    for bp in (auth.bp, f01_customers.bp, f02_orders.bp, f03_edit_cancel.f03_bp, f04_schedule.bp, f05_reports.bp):
        app.register_blueprint(bp)
    @app.template_filter('datetime_vn')
    def datetime_vn(value):
        if not value:
            return '—'
        try:
            return datetime.fromisoformat(str(value)).strftime('%d/%m/%Y %H:%M')
        except ValueError:
            return str(value)

    app.jinja_env.globals.update(ROLE_LABELS=ROLE_LABELS, STATUS_LABELS=STATUS_LABELS)

    @app.before_request
    def database_ready():
        if request.endpoint == 'static':
            return
        try:
            db = database.get_db()
            required = {'customers', 'products', 'orders', 'order_details', 'order_history', 'users'}
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not required.issubset(tables):
                raise sqlite3.DatabaseError('Missing schema')
            database.migrate(db)
        except sqlite3.Error:
            g.user = None
            return render_template('operational_error.html'), 503

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        app.logger.error('SQLite operation failed: %s', error)
        g.user = None
        return render_template('operational_error.html'), 503

    @app.route('/')
    def index():
        if g.user is None:
            return redirect(url_for('auth.login'))
        return render_template('index.html')

    @app.errorhandler(403)
    def forbidden(error):
        return render_template('403.html'), 403
    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(500)
    def error_page(error):
        return render_template("error.html", error=error), error.code
    app.before_request_funcs[None].remove(database_ready)
    app.before_request_funcs[None].insert(0, database_ready)
    return app


if __name__ == '__main__':
    create_app().run(port=5000, debug=False)

