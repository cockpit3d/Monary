"""Authenticated TLS relay to a local P2Pool. No HTTP encapsulation."""
import argparse, hmac, select, socket, socketserver, ssl, threading, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--bind',required=True)
p.add_argument('--port',type=int,default=9491)
p.add_argument('--cert',required=True)
p.add_argument('--key',required=True)
p.add_argument('--token-file',required=True)
a=p.parse_args()
token=Path(a.token_file).read_bytes().strip()
if len(token)!=64:raise SystemExit('Token 256 bits requis')
context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.minimum_version=ssl.TLSVersion.TLSv1_2
context.load_cert_chain(a.cert,a.key)
slots=threading.BoundedSemaphore(8)
class Handler(socketserver.BaseRequestHandler):
 def handle(self):
  if not slots.acquire(False):return
  try:
   self.request.settimeout(8)
   with context.wrap_socket(self.request,server_side=True) as client:
    line=bytearray()
    while len(line)<80 and not line.endswith(b'\n'):
     b=client.recv(1)
     if not b:return
     line.extend(b)
    if not hmac.compare_digest(bytes(line),b'MONARY/1 '+token+b'\n'):return
    with socket.create_connection(('127.0.0.1',3333),5) as pool:
     client.sendall(b'OK\n')
     client.settimeout(10);pool.settimeout(10)
     print('Authenticated relay connection',flush=True)
     idle=time.monotonic()
     while time.monotonic()-idle<180:
      readable,_,_=select.select([client,pool],[],[],0 if client.pending() else 1)
      if client.pending() and client not in readable:readable.append(client)
      for source in readable:
       data=source.recv(65536)
       if not data:return
       (pool if source is client else client).sendall(data)
       idle=time.monotonic()
  except (OSError,ValueError):pass
  finally:slots.release()
class Server(socketserver.ThreadingTCPServer):
 allow_reuse_address=True
 daemon_threads=True
with Server((a.bind,a.port),Handler) as server:
 print('TLS_RELAY_READY '+a.bind+':'+str(a.port)+' -> 127.0.0.1:3333',flush=True)
 server.serve_forever()
