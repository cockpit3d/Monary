"""Standard HTTP CONNECT only. No fallback, traffic wrapping or policy bypass."""
import base64, json, os, socket
from urllib.parse import urlsplit, unquote

def connect(host, port, timeout=8, via_proxy=False):
    if not via_proxy:
        return socket.create_connection((host, port), timeout)
    url = os.environ.get('http_proxy') or os.environ.get('HTTP_PROXY')
    if not url:
        raise OSError('Aucun proxy HTTP configure')
    p = urlsplit(url)
    if p.scheme != 'http' or not p.hostname:
        raise OSError('Proxy HTTP standard requis')
    s = socket.create_connection((p.hostname, p.port or 80), timeout)
    try:
        authority = f'{host}:{port}'
        headers = [f'CONNECT {authority} HTTP/1.1', f'Host: {authority}']
        if p.username is not None:
            credential = unquote(p.username) + ':' + unquote(p.password or '')
            headers.append('Proxy-Authorization: Basic ' + base64.b64encode(credential.encode()).decode())
        s.sendall(('\r\n'.join(headers) + '\r\n\r\n').encode('ascii'))
        response = bytearray()
        while not response.endswith(b'\r\n\r\n'):
            c = s.recv(1)
            if not c or len(response) >= 16384:
                raise OSError('Reponse CONNECT incomplete')
            response.extend(c)
        status = bytes(response).split(b'\r\n',1)[0].split()
        if len(status)<2 or status[1] != b'200':
            raise OSError('CONNECT refuse par le proxy')
        return s
    except BaseException:
        s.close()
        raise

def probe_stratum(host, port, via_proxy=False):
    """Only request a job; never hash or submit a share."""
    with connect(host, port, 8, via_proxy) as s:
        request = {'jsonrpc':'2.0','id':1,'method':'login','params':{'login':'x','pass':'x','agent':'Monary connectivity check','algo':['rx/0']}}
        s.sendall((json.dumps(request)+'\n').encode())
        f = s.makefile('rb')
        line = f.readline(65537)
        if not line or len(line)>65536:
            raise OSError('Aucune reponse Stratum valide')
        try:
            msg=json.loads(line)
            job=msg['result']['job']
            if msg.get('error') or not all(job.get(k) for k in ('blob','job_id','target','seed_hash')):
                raise ValueError()
        except (ValueError,TypeError,KeyError,AttributeError):
            raise OSError('Service distant non compatible Stratum')
