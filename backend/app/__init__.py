"""Catering Batam - Flask Application Factory"""

import os
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
from flask import Flask, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv

load_dotenv()

# Extensions
db = SQLAlchemy()
login_manager = LoginManager()
migrate = Migrate()
csrf = CSRFProtect()

login_manager.login_view = 'auth.login'
login_manager.login_message = 'Silakan login untuk mengakses halaman ini.'
login_manager.login_message_category = 'info'


def _configure_logging(app):
    """Configure structured logging for the application."""
    log_dir = os.path.join(app.root_path, '..', 'logs')
    os.makedirs(log_dir, exist_ok=True)

    class ContextFormatter(logging.Formatter):
        """Formatter that adds request context if available."""
        def format(self, record):
            # Add request context if available
            import re
            from flask import has_request_context, request
            if has_request_context():
                record.url = re.sub(
                    r'(/auth/reset-password/)[^/?#\s]+',
                    r'\1[redacted]',
                    request.url,
                )
                record.method = request.method
                record.remote_addr = request.remote_addr
                record.user_agent = request.headers.get('User-Agent', '')
            else:
                record.url = ''
                record.method = ''
                record.remote_addr = ''
                record.user_agent = ''
            return super().format(record)

    # File handler with rotation (10MB per file, keep 10 files)
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, 'catering_batam.log'),
        maxBytes=10_000_000,
        backupCount=10
    )
    file_handler.setFormatter(ContextFormatter(
        '%(asctime)s %(levelname)s [%(name)s] %(message)s | url=%(url)s method=%(method)s ip=%(remote_addr)s ua="%(user_agent)s"'
    ))
    file_handler.setLevel(logging.INFO)

    # Console handler for development
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(ContextFormatter(
        '%(asctime)s %(levelname)s [%(name)s] %(message)s'
    ))
    console_handler.setLevel(logging.DEBUG if app.debug else logging.INFO)

    # Configure root logger
    app.logger.addHandler(file_handler)
    app.logger.addHandler(console_handler)
    app.logger.setLevel(logging.INFO)
    app.logger.info('Catering Batam application startup')

    # Configure security audit logger (separate JSON Lines log)
    from app.security_logging import create_security_audit_logger
    create_security_audit_logger(app)


def create_app():
    app = Flask(__name__)
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-change-me')
    # Reject oversized request bodies with a clean 413 before any processing
    app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20MB
    # Payment proof upload folder (outside static for security)
    app.config['PAYMENT_PROOF_UPLOAD_FOLDER'] = os.getenv(
        'PAYMENT_PROOF_UPLOAD_FOLDER',
        os.path.join(app.root_path, '..', 'uploads', 'payments')
    )
    # Product originals: raw admin upload kept as-is, outside static/ so the
    # unprocessed bytes are never served directly by Flask
    app.config['PRODUCT_ORIGINAL_UPLOAD_FOLDER'] = os.getenv(
        'PRODUCT_ORIGINAL_UPLOAD_FOLDER',
        os.path.join(app.root_path, '..', 'uploads', 'products')
    )

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    # Import models to register them
    from app import models  # noqa: F401

    @login_manager.user_loader
    def load_user(user_id):
        from app.models import User
        return User.query.get(int(user_id))

    # Register blueprints
    from app.main import bp as main_bp
    app.register_blueprint(main_bp)

    # Exempt Midtrans webhook from CSRF
    from app.main.orders import midtrans_notification
    csrf.exempt(midtrans_notification)

    from app.auth import bp as auth_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')

    from app.admin import bp as admin_bp
    app.register_blueprint(admin_bp, url_prefix='/admin')

    # Check active user on each request
    @app.before_request
    def check_user_active():
        from flask_login import current_user
        from flask import session
        if current_user.is_authenticated and not current_user.is_active:
            from flask_login import logout_user
            from app.security_logging import log_auth_event
            user_id = current_user.id
            username = current_user.username
            role = current_user.role
            logout_user()
            session.clear()
            log_auth_event(
                event='user_logout',
                user_id=user_id,
                username=username,
                role=role,
                status='success',
                reason='Account deactivated during session'
            )

    # Configure logging
    _configure_logging(app)

    # Template context processors
    @app.context_processor
    def utility_processor():
        # Orders needing processing (status = paid) for sidebar badge
        try:
            from app.models import Order
            pending_count = Order.query.filter_by(status=Order.STATUS_PAID).count()
        except Exception:
            pending_count = 0

        ID_MONTHS = [
            'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
            'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'
        ]
        ID_MONTHS_SHORT = [
            'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun',
            'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'
        ]
        ID_DAYS_SHORT = ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min']
        PAYMENT_LABELS = {
            'bank_transfer': 'Transfer Bank',
            'transfer': 'Transfer Bank',
            'qris': 'QRIS',
            'midtrans': 'Midtrans',
            'gopay': 'GoPay',
            'shopeepay': 'ShopeePay',
            'echannel': 'Mandiri Bill',
            'cstore': 'Minimarket',
            'credit_card': 'Kartu Kredit',
            'cod': 'COD',
        }

        def _parse_date(d):
            if isinstance(d, str):
                for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M:%S'):
                    try:
                        return datetime.strptime(d, fmt)
                    except ValueError:
                        continue
                return None
            return d

        def rp(n):
            return 'Rp ' + f'{n:,}'.replace(',', '.')

        def format_id_date(d):
            """Format date with Indonesian month name. Accepts date, datetime, or ISO string."""
            parsed = _parse_date(d)
            if parsed is not None and hasattr(parsed, 'day') and hasattr(parsed, 'month') and hasattr(parsed, 'year'):
                return f'{parsed.day} {ID_MONTHS[parsed.month - 1]} {parsed.year}'
            return str(d)

        def format_id_date_short(d):
            """Format date as '27 Des 2026'."""
            parsed = _parse_date(d)
            if parsed is not None and hasattr(parsed, 'day') and hasattr(parsed, 'month') and hasattr(parsed, 'year'):
                return f'{parsed.day} {ID_MONTHS_SHORT[parsed.month - 1]} {parsed.year}'
            return str(d)

        def format_id_day_date(d):
            """Format date as 'Sen, 28 Des 2026'."""
            parsed = _parse_date(d)
            if parsed is not None and hasattr(parsed, 'weekday'):
                return f'{ID_DAYS_SHORT[parsed.weekday()]}, {parsed.day} {ID_MONTHS_SHORT[parsed.month - 1]} {parsed.year}'
            return str(d)

        def format_id_datetime(dt):
            """Format datetime as '27 Des 2026 10:30'."""
            parsed = _parse_date(dt)
            if parsed is not None and hasattr(parsed, 'hour') and hasattr(parsed, 'minute'):
                return f'{parsed.day} {ID_MONTHS_SHORT[parsed.month - 1]} {parsed.year} {parsed.strftime("%H:%M")}'
            return format_id_date_short(dt)

        def format_payment_method(method):
            if not method:
                return '-'
            key = str(method).strip().lower()
            return PAYMENT_LABELS.get(key, str(method).replace('_', ' ').title())

        def format_address(address, city):
            addr = (address or '').strip().rstrip(',')
            cty = (city or '').strip()
            if not addr:
                return cty or '-'
            if not cty:
                return addr
            if cty.lower() in addr.lower():
                return addr
            return f'{addr}, {cty}'

        from app.auth.forms import LogoutForm
        from app.settings import get_settings, is_store_open, whatsapp_digits
        from app.constants import parse_cut_selections
        logout_form = LogoutForm()
        site_settings = get_settings()
        return dict(
            rp=rp,
            format_id_date=format_id_date,
            format_id_date_short=format_id_date_short,
            format_id_day_date=format_id_day_date,
            format_id_datetime=format_id_datetime,
            format_payment_method=format_payment_method,
            format_address=format_address,
            parse_cut_selections=parse_cut_selections,
            pending_count=pending_count,
            logout_form=logout_form,
            site_settings=site_settings,
            store_is_open=is_store_open(site_settings),
            wa_digits=whatsapp_digits(site_settings.get('whatsapp_number', '')),
        )

    # CLI command: flask midtrans-sync
    @app.cli.command('midtrans-sync')
    def midtrans_sync_command():
        """Sync pending Midtrans orders with Midtrans Get Status API."""
        from app.payments import sync_midtrans_status
        from app.models import Order
        from datetime import timedelta, datetime, timezone

        cutoff = datetime.now(timezone.utc) - timedelta(days=2)
        orders = Order.query.filter(
            Order.status == Order.STATUS_PENDING_PAYMENT,
            Order.midtrans_order_id.isnot(None),
            Order.created_at >= cutoff,
        ).all()

        checked = 0
        paid = 0
        cancelled = 0
        unchanged = 0
        errors = 0

        for order in orders:
            try:
                result = sync_midtrans_status(order, source='cron')
                checked += result.get('checked', 0)
                paid += result.get('paid', 0)
                cancelled += result.get('cancelled', 0)
                unchanged += result.get('unchanged', 0)
                errors += result.get('error', 0)
            except Exception as e:
                errors += 1
                app.logger.error(f'midtrans-sync error for {order.order_code}: {e}')

        print(f'midtrans-sync: checked={checked} paid={paid} cancelled={cancelled} unchanged={unchanged} errors={errors}')

    return app