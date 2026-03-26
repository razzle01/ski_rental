COUNTRY_PHONE_RULES = {
    'ru': {
        'label': 'Россия',
        'flag': '🇷🇺',
        'code': '+7',
        'local_digits': 10,
    },
    'by': {
        'label': 'Беларусь',
        'flag': '🇧🇾',
        'code': '+375',
        'local_digits': 9,
    },
    'kz': {
        'label': 'Казахстан',
        'flag': '🇰🇿',
        'code': '+7',
        'local_digits': 10,
    },
    'am': {
        'label': 'Армения',
        'flag': '🇦🇲',
        'code': '+374',
        'local_digits': 8,
    },
    'az': {
        'label': 'Азербайджан',
        'flag': '🇦🇿',
        'code': '+994',
        'local_digits': 9,
    },
    'kg': {
        'label': 'Кыргызстан',
        'flag': '🇰🇬',
        'code': '+996',
        'local_digits': 9,
    },
    'md': {
        'label': 'Молдова',
        'flag': '🇲🇩',
        'code': '+373',
        'local_digits': 8,
    },
    'tj': {
        'label': 'Таджикистан',
        'flag': '🇹🇯',
        'code': '+992',
        'local_digits': 9,
    },
    'tm': {
        'label': 'Туркменистан',
        'flag': '🇹🇲',
        'code': '+993',
        'local_digits': 8,
    },
    'uz': {
        'label': 'Узбекистан',
        'flag': '🇺🇿',
        'code': '+998',
        'local_digits': 9,
    },
    # Extra supported country outside CIS.
    'de': {
        'label': 'Германия',
        'flag': '🇩🇪',
        'code': '+49',
        'local_digits': 11,
    },
}

COUNTRY_CHOICES = [(key, value['label']) for key, value in COUNTRY_PHONE_RULES.items()]
