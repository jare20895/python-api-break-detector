class Client:
    def __init__(self, host, port=8080):
        self.host = host
        self.port = port

    def fetch(self, path, timeout=30, retries=2):
        return path

    def _internal(self):
        return None


def connect(host, port=8080, *, secure=False):
    return Client(host, port)


def _private_helper(x):
    return x
