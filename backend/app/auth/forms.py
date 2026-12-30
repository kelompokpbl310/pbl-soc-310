"""Authentication forms using Flask-WTF."""

from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Email, Length, EqualTo, Regexp, ValidationError


def validate_strong_password(form, field):
    """Require at least 8 chars with uppercase, lowercase, and a digit."""
    value = field.data or ''
    if len(value) < 8:
        raise ValidationError('Password minimal 8 karakter.')
    if not (
        any(c.isupper() for c in value)
        and any(c.islower() for c in value)
        and any(c.isdigit() for c in value)
    ):
        raise ValidationError(
            'Password harus mengandung huruf besar, huruf kecil, dan angka.'
        )


class LoginForm(FlaskForm):
    username = StringField('Username', validators=[
        DataRequired(message='Username wajib diisi.'),
        Length(min=1, max=50, message='Username tidak valid.'),
    ])
    password = PasswordField('Password', validators=[
        DataRequired(message='Password wajib diisi.'),
    ])
    submit = SubmitField('Login')


class RegistrationForm(FlaskForm):
    fullname = StringField('Nama Lengkap', validators=[
        DataRequired(message='Nama lengkap wajib diisi.'),
        Length(min=1, max=100, message='Nama lengkap tidak valid.'),
    ])
    username = StringField('Username', validators=[
        DataRequired(message='Username wajib diisi.'),
        Length(min=1, max=50, message='Username tidak valid.'),
    ])
    email = StringField('Email', validators=[
        DataRequired(message='Email wajib diisi.'),
        Email(message='Format email tidak valid.'),
        Length(max=120, message='Email terlalu panjang.'),
    ])
    password = PasswordField('Password', validators=[
        DataRequired(message='Password wajib diisi.'),
        Length(min=6, message='Password minimal 6 karakter.'),
    ])
    confirm = PasswordField('Konfirmasi Password', validators=[
        DataRequired(message='Konfirmasi password wajib diisi.'),
        EqualTo('password', message='Password dan konfirmasi tidak cocok.'),
    ])
    submit = SubmitField('Daftar')


class OTPVerificationForm(FlaskForm):
    code = StringField('Kode OTP', validators=[
        DataRequired(message='Kode OTP wajib diisi.'),
        Regexp(r'^\d{6}$', message='Kode harus 6 digit angka.'),
    ])
    submit = SubmitField('Verifikasi')


class ResendOTPForm(FlaskForm):
    submit = SubmitField('Kirim ulang kode')


class LogoutForm(FlaskForm):
    submit = SubmitField('Keluar')


class ForgotPasswordForm(FlaskForm):
    email = StringField('Email', validators=[
        DataRequired(message='Email wajib diisi.'),
        Email(message='Format email tidak valid.'),
        Length(max=120, message='Email terlalu panjang.'),
    ])
    submit = SubmitField('Kirim Link Reset')


class ResetPasswordForm(FlaskForm):
    password = PasswordField('Password Baru', validators=[
        DataRequired(message='Password baru wajib diisi.'),
        validate_strong_password,
    ])
    confirm = PasswordField('Konfirmasi Password', validators=[
        DataRequired(message='Konfirmasi password wajib diisi.'),
        EqualTo('password', message='Password dan konfirmasi tidak cocok.'),
    ])
    submit = SubmitField('Simpan Password')