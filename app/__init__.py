import mimetypes

from flask import Flask

# fotos e banners são .webp; algumas instalações (Windows) não conhecem esse tipo
mimetypes.add_type("image/webp", ".webp")

from app.config import DEV_SECRET_KEY, Config
from app.extensions import csrf, db, migrate


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    if app.config["PRODUCTION"] and app.config["SECRET_KEY"] == DEV_SECRET_KEY:
        raise RuntimeError("Defina a variável SECRET_KEY em produção (ela protege o login do painel).")

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    from app.cli import create_admin, create_platform_admin, import_addresses, import_photos, import_static_banners
    from app.routes import admin_manage, coupons, dispatch, finance, loyalty_admin, pos, promos, push_admin  # noqa: F401  (rotas extras do painel, mesmo blueprint)
    from app.routes.admin import admin_bp
    from app.routes.account import account_bp
    from app.routes.orders import orders_bp
    from app.routes.platform import platform_bp
    from app.routes.public import public_bp, static_url
    from app.services.customers import format_phone, phone_key
    from app.services.hours import local_time
    from app.services.money import brl, money_input
    from app.services.order_display import combo_lines, is_combo, item_view, order_alerts, size_text

    app.register_blueprint(public_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(platform_bp)
    # o pedido é uma API pública em JSON, sem sessão para proteger; o painel segue protegido
    csrf.exempt(orders_bp)
    csrf.exempt(account_bp)  # JSON do site; ver _json_body em routes/account.py

    app.cli.add_command(create_admin)
    app.cli.add_command(create_platform_admin)
    app.cli.add_command(import_photos)
    app.cli.add_command(import_static_banners)
    app.cli.add_command(import_addresses)
    app.jinja_env.filters.update(item_view=item_view, size_text=size_text, is_combo=is_combo, combo_lines=combo_lines, order_alerts=order_alerts, phone=format_phone, any_phone=lambda raw: format_phone(phone_key(raw)) or raw, brl=brl, money_input=money_input, local_time=local_time)
    from app.services.whatsapp import ready_link

    app.jinja_env.globals.update(static_url=static_url, ready_link=ready_link)
    _register_error_pages(app)

    return app


def _register_error_pages(app):
    """Erros comuns explicados em português, em vez das páginas em inglês do Flask."""
    from flask import flash, jsonify, redirect, request
    from flask_wtf.csrf import CSRFError

    def answer(msg, code):
        if request.is_json or request.accept_mimetypes.best == "application/json":
            return jsonify(ok=False, error=msg), code
        flash(msg, "error")
        return redirect(request.referrer or request.path)

    @app.errorhandler(CSRFError)
    def csrf_error(e):
        return answer("Sua sessão do painel expirou ou a página ficou aberta de outro login. Entre de novo; "
                      "o que você estava fazendo não foi salvo.", 400)

    @app.errorhandler(413)
    def too_large(e):
        return answer("Arquivo grande demais (máximo 15 MB). Tire a foto de novo com menos qualidade "
                      "ou mande um print da foto.", 413)
