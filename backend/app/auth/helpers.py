"""Auth helpers - OTP generation, email sending, security logging."""

import os
import hmac
import hashlib
import secrets
import smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone

from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from werkzeug.security import generate_password_hash, check_password_hash
from flask import current_app
from app import db
from app.models import EmailOTP, User


OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
RESEND_MAX_PER_HOUR = 5
RESET_TOKEN_MAX_AGE_SECONDS = 900  # 15 minutes
RESET_TOKEN_SALT = 'password-reset'


def generate_otp_code():
    """Generate a 6-digit OTP code using secrets module."""
    return f'{secrets.randbelow(1000000):06d}'


def hash_otp_code(code):
    """Hash an OTP code using werkzeug generate_password_hash."""
    return generate_password_hash(code)


def check_otp_code(code_hash, code):
    """Check an OTP code against its hash."""
    return check_password_hash(code_hash, code)


def create_otp(user_id, purpose='register'):
    """Create and store a new OTP for a user. Invalidate older unused OTPs."""
    # Invalidate older unused OTPs
    EmailOTP.query.filter_by(
        user_id=user_id, purpose=purpose, consumed_at=None
    ).update({'consumed_at': datetime.now(timezone.utc)})

    code = generate_otp_code()
    code_hash = hash_otp_code(code)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=OTP_EXPIRY_MINUTES)

    otp = EmailOTP(
        user_id=user_id,
        code_hash=code_hash,
        purpose=purpose,
        expires_at=expires_at,
    )
    db.session.add(otp)
    db.session.commit()
    return otp, code


def send_otp_email(email, code, purpose='register'):
    """Send OTP email via SMTP with STARTTLS. Returns (success, error_message)."""
    if os.getenv('MAIL_SUPPRESS_SEND', 'false').lower() in ('true', '1', 'yes'):
        # Development: print code to console only
        current_app.logger.info(f'[OTP SUPPRESSED] Code for {email}: {code}')
        print(f'[OTP SUPPRESSED] Code for {email}: {code}')
        return True, None

    mail_server = os.getenv('MAIL_SERVER')
    mail_port = int(os.getenv('MAIL_PORT', '587'))
    mail_use_tls = os.getenv('MAIL_USE_TLS', 'true').lower() in ('true', '1', 'yes')
    mail_username = os.getenv('MAIL_USERNAME')
    mail_password = os.getenv('MAIL_PASSWORD')
    mail_default_sender = os.getenv('MAIL_DEFAULT_SENDER', 'noreply@cateringbatam.web.id')

    if not mail_server:
        current_app.logger.error('MAIL_SERVER not configured')
        return False, 'Konfigurasi email belum diatur.'

    msg = EmailMessage()
    msg['From'] = mail_default_sender
    msg['To'] = email
    if purpose == 'password_reset':
        msg['Subject'] = 'Kode Reset Password Catering Batam'
        msg.set_content(
            f'Kode reset password Anda adalah: {code}\n\n'
            f'Kode ini berlaku selama {OTP_EXPIRY_MINUTES} menit.\n\n'
            f'Jika Anda tidak meminta reset password di Catering Batam, abaikan email ini.'
        )
    else:
        msg['Subject'] = 'Kode Verifikasi Catering Batam'
        msg.set_content(
            f'Kode verifikasi Anda adalah: {code}\n\n'
            f'Kode ini berlaku selama {OTP_EXPIRY_MINUTES} menit.\n\n'
            f'Jika Anda tidak mendaftar di Catering Batam, abaikan email ini.'
        )

    try:
        with smtplib.SMTP(mail_server, mail_port, timeout=30) as server:
            if mail_use_tls:
                server.starttls()
            if mail_username and mail_password:
                server.login(mail_username, mail_password)
            server.send_message(msg)
        return True, None
    except Exception as e:
        current_app.logger.error(f'Failed to send OTP email: {e}')
        return False, 'Gagal mengirim email. Silakan coba lagi.'


def get_pending_otp(user_id, purpose='register'):
    """Get the latest unconsumed, non-expired OTP for a user."""
    now = datetime.now(timezone.utc)
    otp = EmailOTP.query.filter_by(
        user_id=user_id, purpose=purpose, consumed_at=None
    ).order_by(EmailOTP.created_at.desc()).first()
    if otp is None:
        return None
    expires = otp.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < now:
        return None  # expired
    return otp


def count_recent_sends(user_id, purpose='register', hours=1):
    """Count OTP sends in the last hour for rate limiting."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    return EmailOTP.query.filter(
        EmailOTP.user_id == user_id,
        EmailOTP.purpose == purpose,
        EmailOTP.created_at >= since,
    ).count()


def mask_email(email):
    """Mask email for display: a***@gmail.com"""
    if '@' not in email:
        return email
    local, domain = email.split('@', 1)
    if len(local) <= 1:
        masked_local = local + '***'
    else:
        masked_local = local[0] + '***'
    return f'{masked_local}@{domain}'


def get_app_base_url():
    """Return canonical base URL without trailing slash (never derived from Host header)."""
    base = (current_app.config.get('APP_BASE_URL') or os.getenv('APP_BASE_URL') or '').strip()
    if base:
        return base.rstrip('/')
    if current_app.debug:
        return 'http://127.0.0.1:5000'
    return 'https://cateringbatam.web.id'


def _get_reset_serializer():
    """Build the URLSafeTimedSerializer for password reset links."""
    return URLSafeTimedSerializer(
        current_app.config['SECRET_KEY'],
        salt=RESET_TOKEN_SALT,
        signer_kwargs={'digest_method': hashlib.sha256},
    )


def _password_fingerprint(password_hash):
    """Derive a short HMAC fingerprint of the user's current password hash."""
    secret = current_app.config['SECRET_KEY']
    secret_bytes = secret.encode('utf-8') if isinstance(secret, str) else secret
    return hmac.new(
        secret_bytes,
        (password_hash or '').encode('utf-8'),
        hashlib.sha256,
    ).hexdigest()[:32]


def generate_password_reset_token(user):
    """Create a signed, time-limited, single-use password reset token."""
    payload = {
        'uid': user.id,
        'email': user.email,
        'fp': _password_fingerprint(user.password_hash),
    }
    return _get_reset_serializer().dumps(payload)


def verify_password_reset_token(token, max_age=RESET_TOKEN_MAX_AGE_SECONDS):
    """Verify a password reset token without consuming it.

    Returns (user, None) on success, or (None, reason_code) on failure.
    """
    if not token or not isinstance(token, str):
        return None, 'token_invalid'
    try:
        payload = _get_reset_serializer().loads(token, max_age=max_age)
    except SignatureExpired:
        return None, 'token_expired'
    except BadSignature:
        return None, 'token_invalid'

    if not isinstance(payload, dict):
        return None, 'token_invalid'

    uid = payload.get('uid')
    email = payload.get('email')
    fp = payload.get('fp')
    if not uid or not email or not fp:
        return None, 'token_invalid'

    user = db.session.get(User, uid)
    if user is None or not user.is_active:
        return None, 'token_invalid'
    if user.email != email:
        return None, 'token_invalid'

    expected_fp = _password_fingerprint(user.password_hash)
    if not hmac.compare_digest(expected_fp, str(fp)):
        return None, 'token_invalid'

    return user, None


def record_password_reset_request(user_id):
    """Record a non-usable placeholder row in EmailOTP solely for throttling/cooldown."""
    now = datetime.now(timezone.utc)
    placeholder = EmailOTP(
        user_id=user_id,
        code_hash=hash_otp_code(secrets.token_hex(32)),
        purpose='password_reset',
        expires_at=now + timedelta(seconds=RESET_TOKEN_MAX_AGE_SECONDS),
    )
    db.session.add(placeholder)
    db.session.commit()
    return placeholder


def send_password_reset_email(email, reset_url):
    """Send password reset link email via SMTP (HTML + plain text).

    Never logs the raw token or full reset URL to application log files.
    Returns (success, error_message).
    """
    if os.getenv('MAIL_SUPPRESS_SEND', 'false').lower() in ('true', '1', 'yes'):
        current_app.logger.info(
            'Password reset email suppressed for %s', mask_email(email)
        )
        print(f'[PASSWORD RESET SUPPRESSED] Email suppressed for {mask_email(email)}')
        return True, None

    mail_server = os.getenv('MAIL_SERVER')
    mail_port = int(os.getenv('MAIL_PORT', '587'))
    mail_use_tls = os.getenv('MAIL_USE_TLS', 'true').lower() in ('true', '1', 'yes')
    mail_username = os.getenv('MAIL_USERNAME')
    mail_password = os.getenv('MAIL_PASSWORD')
    mail_default_sender = os.getenv('MAIL_DEFAULT_SENDER', 'noreply@cateringbatam.web.id')

    if not mail_server:
        current_app.logger.error('MAIL_SERVER not configured')
        return False, 'Konfigurasi email belum diatur.'

    expiry_minutes = RESET_TOKEN_MAX_AGE_SECONDS // 60
    msg = EmailMessage()
    msg['From'] = mail_default_sender
    msg['To'] = email
    msg['Subject'] = 'Reset Password Catering Batam'
    msg.set_content(
        'Kami menerima permintaan untuk mengatur ulang password akun Catering Batam Anda.\n\n'
        f'Buka tautan berikut untuk membuat password baru:\n{reset_url}\n\n'
        f'Tautan ini berlaku selama {expiry_minutes} menit dan hanya dapat digunakan satu kali.\n\n'
        'Jika Anda tidak meminta reset password, abaikan email ini.'
    )
    msg.add_alternative(
        f'''<!doctype html>
<html lang="id">
  <body style="font-family:Arial,sans-serif;background:#f2e8c6;padding:24px;color:#2b1a12;">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #e4dac1;border-radius:12px;padding:28px;">
      <h2 style="margin:0 0 12px;color:#a73121;">Reset Password Catering Batam</h2>
      <p style="margin:0 0 16px;line-height:1.5;font-size:14px;">
        Kami menerima permintaan untuk mengatur ulang password akun Catering Batam Anda.
        Klik tombol di bawah ini untuk membuat password baru:
      </p>
      <p style="margin:24px 0;text-align:center;">
        <a href="{reset_url}" style="display:inline-block;background:#a73121;color:#ffffff;text-decoration:none;padding:12px 24px;border-radius:9999px;font-weight:bold;font-size:14px;">
          Atur Ulang Password
        </a>
      </p>
      <p style="margin:0 0 12px;line-height:1.5;font-size:12px;color:#5b4639;">
        Tautan ini berlaku selama {expiry_minutes} menit dan hanya dapat digunakan satu kali.
      </p>
      <p style="margin:0 0 12px;line-height:1.5;font-size:12px;color:#5b4639;word-break:break-all;">
        Jika tombol tidak berfungsi, salin dan buka tautan berikut di browser Anda:<br />
        <a href="{reset_url}" style="color:#a73121;">{reset_url}</a>
      </p>
      <p style="margin:16px 0 0;line-height:1.5;font-size:12px;color:#7c685a;">
        Jika Anda tidak meminta reset password, abaikan email ini.
      </p>
    </div>
  </body>
</html>''',
        subtype='html',
    )

    try:
        with smtplib.SMTP(mail_server, mail_port, timeout=30) as server:
            if mail_use_tls:
                server.starttls()
            if mail_username and mail_password:
                server.login(mail_username, mail_password)
            server.send_message(msg)
        return True, None
    except Exception as e:
        current_app.logger.error('Failed to send password reset email: %s', type(e).__name__)
        return False, 'Gagal mengirim email. Silakan coba lagi.'