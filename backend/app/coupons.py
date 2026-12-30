"""Centralized server-side coupon configuration and validation helpers."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CouponSpec:
    code: str
    discount_type: str  # 'fixed' or 'percent'
    value: int          # rupiah for fixed, percentage (1-100) for percent
    min_subtotal: int = 0
    max_discount: int | None = None
    label: str = ''


COUPONS = {
    'MBEEK-PBL310': CouponSpec(
        code='MBEEK-PBL310',
        discount_type='fixed',
        value=10000,
        min_subtotal=50000,
        label='Potongan Rp 10.000 (Easter Egg Kambing)',
    ),
    'BATAM-HIDDEN': CouponSpec(
        code='BATAM-HIDDEN',
        discount_type='fixed',
        value=15000,
        min_subtotal=75000,
        label='Potongan Rp 15.000 (Easter Egg Beranda)',
    ),
    'TEAM-PBL310': CouponSpec(
        code='TEAM-PBL310',
        discount_type='percent',
        value=10,
        min_subtotal=100000,
        max_discount=50000,
        label='Diskon 10% maks Rp 50.000 (Easter Egg Tim)',
    ),
    'TORPEDO40K': CouponSpec(
        code='TORPEDO40K',
        discount_type='fixed',
        value=40000,
        min_subtotal=0,
        label='Potongan Rp 40.000 (Easter Egg Torpedo)',
    ),
}

MIN_PAYABLE_TOTAL = 1000  # Hard floor: harga tidak pernah Rp 0 / minus


def normalize_coupon_code(raw_code: str | None) -> str:
    return (raw_code or '').strip().upper()


def calculate_discount(code: str, subtotal: int) -> tuple[CouponSpec, int, int]:
    """Validate coupon code against subtotal and return (spec, discount_amount, final_total).

    Raises ValueError with a user-facing Indonesian message if invalid.
    """
    spec = COUPONS.get(code)
    if not spec:
        raise ValueError(f'Kode diskon "{code}" tidak valid atau sudah tidak aktif.')

    if subtotal < spec.min_subtotal:
        raise ValueError(
            f'Kode {code} memerlukan minimal belanja Rp {spec.min_subtotal:,}.'.replace(',', '.')
        )

    if spec.discount_type == 'fixed':
        discount = spec.value
    elif spec.discount_type == 'percent':
        discount = (subtotal * spec.value) // 100
        if spec.max_discount is not None:
            discount = min(discount, spec.max_discount)
    else:
        raise ValueError('Konfigurasi kupon tidak valid.')

    # Hard floor so total_price never drops below MIN_PAYABLE_TOTAL
    max_allowed_discount = max(0, subtotal - MIN_PAYABLE_TOTAL)
    discount = min(discount, max_allowed_discount)
    final_total = subtotal - discount

    return spec, discount, final_total
