COUNTRY_PHONE_RULES = {
    'ru': {
        'label': 'Россия',
        'code': '+7',
        'local_digits': 10,
    },
    'de': {
        'label': 'Германия',
        'code': '+49',
        'local_digits': 11,
    },
    'by': {
        'label': 'Беларусь',
        'code': '+375',
        'local_digits': 9,
    },
    'kz': {
        'label': 'Казахстан',
        'code': '+7',
        'local_digits': 10,
    },
}

COUNTRY_CHOICES = [(key, value['label']) for key, value in COUNTRY_PHONE_RULES.items()]
