import io
import json
import sys
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/"model"/"hotspot"))
from region import calculate
worker=threading.Lock()

class Handler(SimpleHTTPRequestHandler):
    def reply(self,code,content):
        data=json.dumps(content,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path!="/api/forecast":
            return self.reply(404,{"error":"接口不存在"})
        origin=self.headers.get("Origin")
        if origin and urlparse(origin).netloc!=self.headers.get("Host"):
            return self.reply(403,{"error":"请从本机工作台提交"})
        if self.headers.get_content_type()!="application/zip":
            return self.reply(415,{"error":"需要 application/zip 数据包"})
        try:
            size=int(self.headers.get("Content-Length","0"))
        except ValueError:
            size=0
        if not 0<size<=32_000_000:
            return self.reply(413,{"error":"ZIP 大小应在 32 MB 以内"})
        if not worker.acquire(blocking=False):
            return self.reply(409,{"error":"已有计算正在运行，请稍后重试"})
        try:
            result=calculate(self.rfile.read(size))
        except (ValueError,KeyError,IndexError,TypeError,AttributeError,zipfile.BadZipFile,RuntimeError,OverflowError) as exc:
            return self.reply(422,{"error":str(exc)})
        finally:
            worker.release()
        self.reply(200,result)

if __name__=="__main__":
    print("http://127.0.0.1:5186",flush=True)
    ThreadingHTTPServer(("127.0.0.1",5186),partial(Handler,directory=str(ROOT/"dist"))).serve_forever()


