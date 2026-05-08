"""
Equipment recommendation rules.

Sizes in inventory:
  - ski / snowboard: item.size = length in cm, e.g. "165", "152"
                     item.width = waist width in mm, e.g. "70", "265"
  - boots / snowboard_boots: item.size = "RU 44", "RU 40.5" or plain "43"
  - poles: item.size = length in cm, e.g. "120"

Riding style width thresholds:
  Skis (waist mm):       piste ≤80 / universal 81-99 / freeride ≥100
  Snowboards (waist mm): piste ≤252 / universal 253-264 / freeride ≥265
"""

_SKI_LEVEL_DELTA = {
    'beginner':     (-20, -10),
    'intermediate': (-10,   0),
    'advanced':     (  0,  10),
}

_SNOWBOARD_LEVEL_DELTA = {
    'beginner':     (-25, -15),
    'intermediate': (-20, -10),
    'advanced':     (-15,  -5),
}

_SKI_STYLE_WIDTH = {
    'piste':     (0,   80),
    'universal': (81,  99),
    'freeride':  (100, 9999),
}

_SNOWBOARD_STYLE_WIDTH = {
    'piste':     (0,   252),
    'universal': (253, 264),
    'freeride':  (265, 9999),
}


def _parse_cm(size_str):
    try:
        return int((size_str or '').strip())
    except ValueError:
        return None


def _parse_width(width_str):
    try:
        return int((width_str or '').strip())
    except ValueError:
        return None


def _parse_boot_size(size_str):
    """Handle 'RU 44', 'RU 40.5', '43', '43.5'."""
    s = (size_str or '').strip()
    parts = s.split()
    token = parts[-1] if parts else s
    try:
        return float(token)
    except ValueError:
        return None


def _weight_adj(weight_kg):
    if weight_kg is None:
        return 0
    if weight_kg < 60:
        return -5
    if weight_kg > 90:
        return 5
    return 0


def _by_length(items, min_len, max_len):
    return [item for item in items
            if (l := _parse_cm(item.size)) is not None and min_len <= l <= max_len]


def _filter_by_style_width(items, style, style_map):
    """Filter items by waist width for riding style. Items without width pass through."""
    if not style or style not in style_map:
        return items
    min_w, max_w = style_map[style]
    result = []
    for item in items:
        w = _parse_width(item.width)
        if w is None or min_w <= w <= max_w:
            result.append(item)
    return result


def recommend_skis(height_cm, level, skis, weight_kg=None, style=None):
    min_d, max_d = _SKI_LEVEL_DELTA.get(level, (-20, 10))
    adj = _weight_adj(weight_kg)
    by_length = _by_length(skis, height_cm + min_d + adj, height_cm + max_d + adj)
    return _filter_by_style_width(by_length, style, _SKI_STYLE_WIDTH)


def recommend_snowboards(height_cm, level, boards, weight_kg=None, style=None):
    min_d, max_d = _SNOWBOARD_LEVEL_DELTA.get(level, (-25, -5))
    adj = _weight_adj(weight_kg)
    by_length = _by_length(boards, height_cm + min_d + adj, height_cm + max_d + adj)
    return _filter_by_style_width(by_length, style, _SNOWBOARD_STYLE_WIDTH)


def recommend_boots(shoe_size, boots):
    """Match boots within ±0.5 EU/RU of shoe_size."""
    result = []
    for item in boots:
        size = _parse_boot_size(item.size)
        if size is not None and abs(size - shoe_size) <= 0.5:
            result.append(item)
    return result


def recommend_poles(height_cm, poles):
    """Alpine formula: height × 0.68, range ±10 cm."""
    target = height_cm * 0.68
    result = []
    for item in poles:
        length = _parse_cm(item.size)
        if length is not None and abs(length - target) <= 10:
            result.append(item)
    return result


def _item_detail(item):
    if item is None:
        return None
    return {
        'id': item.id,
        'kind': item.kind,
        'brand': item.brand,
        'model': item.model,
        'size': item.size,
        'price_day': str(item.price_day),
        'image_url': item.image_url,
    }


def _at(lst, index):
    if not lst:
        return None
    return lst[index] if index < len(lst) else lst[-1]


def build_ski_sets(skis, ski_boots, poles, max_sets=2):
    if not skis:
        return []
    result = []
    for i in range(min(len(skis), max_sets)):
        result.append({
            'ski':   _item_detail(skis[i]),
            'boots': _item_detail(_at(ski_boots, i)),
            'poles': _item_detail(_at(poles, i)),
        })
    return result


def build_snowboard_sets(boards, sb_boots, max_sets=2):
    if not boards:
        return []
    result = []
    for i in range(min(len(boards), max_sets)):
        result.append({
            'snowboard': _item_detail(boards[i]),
            'boots':     _item_detail(_at(sb_boots, i)),
        })
    return result
