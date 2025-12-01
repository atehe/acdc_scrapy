from http.cookies import SimpleCookie


def cookie_to_dict(cookie_str):
    cookie = SimpleCookie()
    cookie.load(cookie_str)
    return {key: morsel.value for key, morsel in cookie.items()}


def is_float(value):
    try:
        float(value)
        return True
    except ValueError:
        return False
