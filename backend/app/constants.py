"""Shared constants and validation helpers for whole-goat cut customization."""

import json

GOAT_CUTS = [
    {
        'id': 1,
        'key': 'leher',
        'label': 'Leher',
        'desc': 'Cocok untuk gulai, sop, atau masakan yang dimasak perlahan.',
        'recommended_menu': 'Gulai Kambing',
        'allowed_menus': ['Gulai Kambing', 'Sop Kambing', 'Tongseng Kambing', 'Krengsengan'],
    },
    {
        'id': 2,
        'key': 'bahu',
        'label': 'Bahu',
        'desc': 'Cocok untuk semur, gulai, atau masakan lambat.',
        'recommended_menu': 'Gulai Kambing',
        'allowed_menus': ['Gulai Kambing', 'Semur Kambing', 'Rendang Kambing', 'Kari Kambing'],
    },
    {
        'id': 3,
        'key': 'rangka_iga',
        'label': 'Rangka Iga',
        'desc': 'Potongan bertulang untuk kaldu, sop, dan gulai.',
        'recommended_menu': 'Sop Iga',
        'allowed_menus': ['Sop Iga', 'Gulai Kambing', 'Tengkleng', 'Iga Bakar'],
    },
    {
        'id': 4,
        'key': 'loin',
        'label': 'Loin',
        'desc': 'Bagian pinggang yang cocok untuk sate atau panggang.',
        'recommended_menu': 'Sate Kambing',
        'allowed_menus': ['Sate Kambing', 'Kambing Guling', 'Tongseng Kambing', 'Bumbu Kecap'],
    },
    {
        'id': 5,
        'key': 'sirloin',
        'label': 'Sirloin',
        'desc': 'Bagian punggung belakang yang cocok untuk sate atau bakar.',
        'recommended_menu': 'Sate Kambing',
        'allowed_menus': ['Sate Kambing', 'Kambing Bakar', 'Kambing Guling', 'Lada Hitam'],
    },
    {
        'id': 6,
        'key': 'paha_belakang',
        'label': 'Paha Belakang',
        'desc': 'Cocok untuk semur atau sate.',
        'recommended_menu': 'Semur Kambing',
        'allowed_menus': ['Semur Kambing', 'Sate Kambing', 'Kambing Guling', 'Rendang Kambing'],
    },
    {
        'id': 7,
        'key': 'sengkel_belakang',
        'label': 'Sengkel Belakang',
        'desc': 'Cocok untuk masakan berkuah yang dimasak lama.',
        'recommended_menu': 'Sop Kambing',
        'allowed_menus': ['Sop Kambing', 'Tengkleng', 'Gulai Kambing', 'Tongseng Kambing'],
    },
    {
        'id': 8,
        'key': 'dada',
        'label': 'Dada',
        'desc': 'Cocok untuk sop atau gulai.',
        'recommended_menu': 'Gulai Kambing',
        'allowed_menus': ['Gulai Kambing', 'Sop Kambing', 'Kari Kambing', 'Tengkleng'],
    },
    {
        'id': 9,
        'key': 'samping',
        'label': 'Samping',
        'desc': 'Cocok untuk masakan berkuah atau cincang.',
        'recommended_menu': 'Tongseng Kambing',
        'allowed_menus': ['Tongseng Kambing', 'Gulai Kambing', 'Krengsengan', 'Nasi Kebuli'],
    },
    {
        'id': 10,
        'key': 'sengkel_depan',
        'label': 'Sengkel Depan',
        'desc': 'Cocok untuk kaldu dan masakan lambat.',
        'recommended_menu': 'Sop Kambing',
        'allowed_menus': ['Sop Kambing', 'Tengkleng', 'Gulai Kambing', 'Kaldu Kambing'],
    },
]

GOAT_CUTS_BY_KEY = {cut['key']: cut for cut in GOAT_CUTS}
GOAT_CUTS_BY_ID = {cut['id']: cut for cut in GOAT_CUTS}


def get_default_cut_selections():
    """Return a dict mapping every cut key to its recommended menu."""
    return {cut['key']: cut['recommended_menu'] for cut in GOAT_CUTS}


def validate_cut_selections(raw_value):
    """Validate and normalize a JSON string (or dict) of cut selections.

    Returns (normalized_json_str, error_message).
    """
    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        # Default to automatic recommendations if caller didn't send selections
        return json.dumps(get_default_cut_selections(), ensure_ascii=False, sort_keys=True), None

    if isinstance(raw_value, str):
        try:
            data = json.loads(raw_value)
        except (TypeError, ValueError):
            return None, 'Pilihan olahan potongan kambing tidak valid.'
    elif isinstance(raw_value, dict):
        data = raw_value
    else:
        return None, 'Pilihan olahan potongan kambing tidak valid.'

    if not isinstance(data, dict):
        return None, 'Format pilihan potongan kambing tidak valid.'

    normalized = {}
    for cut in GOAT_CUTS:
        key = cut['key']
        chosen = data.get(key)
        if not chosen:
            chosen = cut['recommended_menu']
        chosen_str = str(chosen).strip()
        if chosen_str not in cut['allowed_menus']:
            return None, f'Pilihan menu "{chosen_str}" tidak valid untuk bagian {cut["label"]}.'
        normalized[key] = chosen_str

    return json.dumps(normalized, ensure_ascii=False, sort_keys=True), None


def parse_cut_selections(raw_value):
    """Parse stored JSON cut_selections into a list of (label, menu) pairs."""
    if not raw_value:
        return []
    try:
        data = json.loads(raw_value) if isinstance(raw_value, str) else raw_value
    except (TypeError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    result = []
    for cut in GOAT_CUTS:
        menu = data.get(cut['key'])
        if menu:
            result.append((cut['label'], str(menu)))
    return result
