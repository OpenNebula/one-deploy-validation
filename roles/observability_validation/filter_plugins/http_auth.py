"""Build the Authorization header before passing credentials to a no_log module."""
import base64


def probe_authorization(services):
    headers = {}
    for service, credentials in services.items():
        if credentials.get('token'):
            headers[service] = 'Bearer ' + credentials['token']
        elif credentials.get('username'):
            password = credentials.get('password', '')
            if service == 'grafana' and not password:
                continue
            pair = f"{credentials['username']}:{password}".encode()
            headers[service] = 'Basic ' + base64.b64encode(pair).decode('ascii')
    return headers


class FilterModule:
    def filters(self):
        return {'odv_probe_authorization': probe_authorization}
