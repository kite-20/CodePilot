"""CodePilot local viewer. No static directory listing or arbitrary task/command dispatch."""
import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from m5.archive import Archive
from m5.live import Live, Unavailable

WEB = Path(__file__).parent/'web'
ASSETS = {'/':('index.html','text/html'), '/app.js':('app.js','text/javascript'),
          '/style.css':('style.css','text/css'), '/logo.svg':('logo.svg','image/svg+xml')}


class Server(ThreadingHTTPServer):
    def __init__(self, port=8765, live=None):
        self.archive=Archive()
        self.live=live or Live()
        self.token=secrets.token_hex(24)
        super().__init__(('127.0.0.1',port),Handler)
        self.host='127.0.0.1:'+str(self.server_port)


class Handler(BaseHTTPRequestHandler):
    timeout=10
    server_version='CodePilot'
    sys_version=''

    def log_message(self,*args):
        pass

    def reply(self,data,status=200,mime='application/json'):
        if not isinstance(data,bytes):
            data=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:
            return self.reply({'error':'只允许本机访问'},403)
        try:
            if self.path in ASSETS:
                name,mime=ASSETS[self.path]
                return self.reply((WEB/name).read_bytes(),mime=mime)
            if self.path=='/api/index':
                return self.reply(dict(self.server.archive.index,nonce=self.server.token))
            key=re.fullmatch(r'/api/history/([a-z]+)/([ABCD])',self.path)
            if key and key.groups() in self.server.archive.details:
                return self.reply(self.server.archive.details[key.groups()])
            key=re.fullmatch(r'/api/live(?:/([0-9a-f]{32}))?',self.path)
            if key:
                view=self.server.live.status(key[1])
                if view or not key[1]:
                    return self.reply(view)
            return self.reply({'error':'没有可核验的记录。'},404)
        except Exception:
            return self.reply({'error':'记录暂时不可读，请检查本地文件。'},503)

    def do_POST(self):
        if (self.headers.get('Host')!=self.server.host or self.headers.get('Origin')!='http://'+self.server.host
                or self.headers.get('X-CodePilot')!=self.server.token or self.headers.get('Content-Type')!='application/json'):
            return self.reply({'error':'仅接受本地页面操作。'},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 1<=size<=256 or self.headers.get('Transfer-Encoding'):
                raise ValueError
            body=json.loads(self.rfile.read(size))
            if self.path=='/api/check' and body=={}:
                self.server.live.check()
                return self.reply({'ready':True})
            if self.path in ('/api/start','/api/resume'):
                tid=self.server.live.start(body,self.path=='/api/resume')
                return self.reply({'id':tid},202)
            raise ValueError
        except Unavailable as exc:
            return self.reply({'error':str(exc)},409)
        except (ValueError,TypeError):
            return self.reply({'error':'请选择有效的本地任务或核对版本。'},400)
        except Exception:
            return self.reply({'error':'本地运行环境不可用，未切换至历史数据。'},503)
