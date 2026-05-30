"""
Equipment recommendation rules.

Sizes in inventory:
  - ski / snowboard: item.size = length in cm, e.g. "165", "152"
                     item.width = waist width in mm, e.g. "70", "265"
  - boots / snowboard_boots: item.size = "44", "40.5", "43"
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

_BINDING_DIN_BY_WEIGHT = [
    (30, 1.5),
    (38, 2.0),
    (48, 2.5),
    (57, 3.5),
    (67, 4.5),
    (79, 5.5),
    (95, 6.5),
]

_BINDING_LEVEL_ADJ = {
    'beginner': -0.75,
    'intermediate': 0.0,
    'advanced': 1.0,
}

_BINDING_STYLE_ADJ = {
    'piste': 0.0,
    'universal': 0.25,
    'freeride': 0.5,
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
    """Handle '44', '40.5', '43.5'."""
    try:
        return float((size_str or '').strip())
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


def _item_length(item):
    """Return length in cm: use integer field first, fall back to parsing size string."""
    if item.length is not None:
        return item.length
    return _parse_cm(item.size)


def _by_length(items, min_len, max_len):
    return [item for item in items
            if (l := _item_length(item)) is not None and min_len <= l <= max_len]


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


def _round_to_half(value):
    return round(value * 2) / 2


def estimate_binding_din(weight_kg, height_cm=None, level='beginner', style='piste'):
    """
    Estimate alpine ski binding DIN without boot sole length.

    This is an operational hint for rental staff, not an ISO 11088 setting. A
    proper binding release value requires boot sole length and technician check.
    """
    if weight_kg is None:
        return None

    weight = int(weight_kg)
    if weight <= 0:
        return None

    base = 7.5
    for max_weight, din in _BINDING_DIN_BY_WEIGHT:
        if weight < max_weight:
            base = din
            break

    height_adj = 0.0
    if height_cm:
        height = int(height_cm)
        if height < 150:
            height_adj = -0.5
        elif height >= 190:
            height_adj = 0.5

    estimated = (
        base
        + height_adj
        + _BINDING_LEVEL_ADJ.get(level, 0.0)
        + _BINDING_STYLE_ADJ.get(style, 0.0)
    )
    return max(0.75, min(12.0, _round_to_half(estimated)))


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
        length = _item_length(item)
        if length is not None and abs(length - target) <= 10:
            result.append(item)
    return result


def _item_detail(item):
    if item is None:
        return None
    size_display = str(item.length) if item.length is not None else item.size
    return {
        'id': item.id,
        'kind': item.kind,
        'brand': item.brand,
        'model': item.model,
        'size': size_display,
        'price_day': str(item.price_day),
        'image_url': item.image.url if item.image else '',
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
