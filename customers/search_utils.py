import re


def normalize_digits(value):
    return re.sub(r'\D', '', value or '')


def customer_matches_query(customer, query, digits_query):
    query_text = (query or '').casefold()
    if query_text in (customer.name or '').casefold():
        return True

    phone = customer.phone or ''
    phone_code = customer.phone_code or ''
    full_phone = f'{phone_code}{phone}'

    if query_text in full_phone.casefold():
        return True

    if digits_query:
        phone_digits = normalize_digits(phone)
        full_phone_digits = normalize_digits(full_phone)
        if digits_query in phone_digits or digits_query in full_phone_digits:
            return True

    return False
