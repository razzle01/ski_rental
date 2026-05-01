_LEVEL_DELTA = {
    'beginner':     (-20, -10),
    'intermediate': (-10,   0),
    'advanced':     (  0,  10),
}


def _parse_length(size_str):
    try:
        return int((size_str or '').strip())
    except ValueError:
        return None


def recommend_skis(height_cm: int, level: str, available_skis, weight_kg: int | None = None) -> list[int]:
    """Return IDs of skis whose size (length) fits the rider's height, weight, and level."""
    min_delta, max_delta = _LEVEL_DELTA.get(level, (-20, 10))

    if weight_kg is not None:
        if weight_kg < 60:
            min_delta -= 5
            max_delta -= 5
        elif weight_kg > 90:
            min_delta += 5
            max_delta += 5

    min_len = height_cm + min_delta
    max_len = height_cm + max_delta

    result = []
    for item in available_skis:
        length = _parse_length(item.size)
        if length is not None and min_len <= length <= max_len:
            result.append(item.id)
    return result
