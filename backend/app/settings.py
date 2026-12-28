"""Site settings helpers backed by the existing `settings` table (app.models.Setting)."""

import re
from urllib.parse import urlparse
from app import db
from app.models import Setting


DEFAULT_SETTINGS = {
    # Profil & Kontak
    'store_name': 'Catering Batam',
    'whatsapp_number': '+62 812 699 9825',
    'kitchen_address': 'Batam Centre, Kota Batam',
    'operating_hours': 'Senin–Minggu 08.00–20.00',
    'google_maps_embed_url': 'https://maps.google.com/maps?q=1.1186432207590533,104.04842711782165&z=14&output=embed',
    'social_instagram': '',
    'social_facebook': '',
    'social_youtube': '',
    # Aturan Pesanan
    'store_is_open': '1',
    'store_closed_message': 'Mohon maaf, toko sedang tutup sementara dan belum menerima pesanan baru.',
    'min_lead_days': '2',
    'min_order_amount': '0',
    'delivery_info': 'Gratis antar ke seluruh wilayah Kota Batam.',
    # Konten Beranda & Tentang
    'hero_title': 'Catering Aqiqah\nTerbaik Di Batam',
    'hero_subtitle': (
        'Menyediakan Catering Dan Aqiqah Untuk Berbagai Acara Keluarga, Syukuran, '
        'Hingga Bento Box Harian Dengan Pilihan Menu Sate, Gulai, Kebuli, Dan '
        'Kambing Guling Khas Rempah Pilihan.'
    ),
    'footer_description': (
        'Layanan catering aqiqah, kambing guling, dan nasi kotak syukuran nomor satu '
        'di Batam. Halal, higienis, dan terpercaya sejak 2015.'
    ),
    'about_history': (
        'Catering Batam lahir pada 2015 dari keinginan sederhana: memastikan setiap keluarga '
        'di Batam dapat menyelenggarakan aqiqah dan syukuran dengan lancar, halal, dan penuh '
        'kehangatan — tanpa repot mengurus belanja, masak, dan antar.\n\n'
        'Kami mulai dari dapur kecil di Batam Centre dengan satu kuali sate dan satu kompor '
        'guling. Saat ini, tim kami telah melayani lebih dari 5.000 acara aqiqah dan syukuran '
        'di seluruh wilayah Kota Batam — dari Batam Centre, Bengkong, Batu Aji, hingga Nongsa.\n\n'
        'Setiap kambing yang kami olah dipilih langsung dari peternak terpercaya: sehat, cukup '
        'umur, dan bebas cacat. Penyembelihan dilakukan oleh penyembelih bersertifikat yang '
        'menyebut nama sohibul aqiqah, sesuai syariat. Daging diolah di dapur higienis standar '
        'HACCP, dikemas rapi dalam kotak tahan panas, dan diantar tepat waktu ke lokasi acara.'
    ),
    'about_vision': (
        'Menjadi mitra catering aqiqah terpercaya nomor satu di Kepulauan Riau, yang dikenal '
        'kejujuran prosesnya, kelezatan masakannya, dan kehangatan pelayanannya.'
    ),
    'about_mission': (
        "Menyediakan hewan qurban aqiqah yang syar'i, sehat, dan berkualitas\n"
        'Menghadirkan hidangan khas rempah Batam dengan cita rasa autentik\n'
        'Memberikan dokumentasi transparan: foto, video, dan sertifikat bernama anak\n'
        'Mengantar tepat waktu ke seluruh wilayah Batam tanpa biaya tambahan\n'
        'Membangun hubungan jangka panjang dengan setiap keluarga yang kami layani'
    ),
}


def get_settings():
    """Return all site settings merged on top of DEFAULT_SETTINGS."""
    data = dict(DEFAULT_SETTINGS)
    try:
        rows = Setting.query.all()
        for row in rows:
            if row.key in data and row.value is not None:
                data[row.key] = row.value
    except Exception:
        # During CLI commands / initial table setup before migrations exist
        pass
    return data


def get_setting(key, default=None):
    """Return a single setting value with fallback to DEFAULT_SETTINGS or `default`."""
    fallback = DEFAULT_SETTINGS.get(key, default) if default is None else default
    try:
        row = db.session.get(Setting, key)
        if row is not None and row.value is not None:
            return row.value
    except Exception:
        pass
    return fallback


def set_setting(key, value):
    """Upsert a single setting value in the database (caller commits)."""
    row = db.session.get(Setting, key)
    val_str = '' if value is None else str(value)
    if row is None:
        row = Setting(key=key, value=val_str)
        db.session.add(row)
    else:
        row.value = val_str
    return row


def is_store_open(settings=None):
    src = settings if settings is not None else get_settings()
    return str(src.get('store_is_open', '1')).strip().lower() in ('1', 'true', 'yes', 'on')


def get_int_setting(key, default=0, settings=None):
    src = settings if settings is not None else get_settings()
    try:
        val = int(str(src.get(key, default)).strip())
        return max(0, val)
    except (TypeError, ValueError):
        return default


def whatsapp_digits(raw):
    """Extract digits only for wa.me links."""
    return re.sub(r'\D+', '', str(raw or ''))


def is_valid_https_url(url):
    if not url:
        return True
    parsed = urlparse(url)
    return parsed.scheme == 'https' and bool(parsed.netloc)


def is_valid_maps_embed_url(url):
    if not url:
        return True
    parsed = urlparse(url)
    if parsed.scheme != 'https':
        return False
    host = (parsed.netloc or '').lower()
    path = parsed.path or ''
    if host == 'www.google.com' and path.startswith('/maps/embed'):
        return True
    if host in ('maps.google.com', 'www.google.com') and 'output=embed' in (parsed.query or ''):
        return True
    return False
