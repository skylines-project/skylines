# -*- coding: utf-8 -*-


def html_error(code, name, description):
    return (
        "<!doctype html>\n"
        "<html>\n"
        "<head>\n"
        "<title>{code} {name}</title>\n"
        "</head>\n"
        "<body>\n"
        "<h1>{name}</h1>\n"
        "<p>{description}</p>\n"
        "</body>\n"
        "</html>"
    ).format(code=code, name=name, description=description)


def registered_session_id(tracking_key):
    return 0x80000000 | (tracking_key & 0x00FFFFFF)


def track(http_client, method, **params):
    if method == "GET":
        return http_client.get("/track.php", query_string=params)
    return http_client.post("/track.php", data=params)


def client_php(http_client, method, **params):
    if method == "GET":
        return http_client.get("/client.php", query_string=params)
    return http_client.post("/client.php", data=params)
