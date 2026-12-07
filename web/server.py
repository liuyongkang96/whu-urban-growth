import io
import importlib.util
import json
import sys
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qs
ROOT=Path(__file__).resolve().parent
from places import api_key,search_places,nearby_facilities,compare_activity_areas
from opportunities import build_opportunities,inspect_candidate
worker=threading.Lock()

class Handler(SimpleHTTPRequestHandler):
    def reply(self,code,content):
        data=json.dumps(content,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed=urlparse(self.path)
        if parsed.path=="/api/health":
            return self.reply(200,{"service":"whu-urban-growth","ak_configured":bool(api_key()),
                "forecast_available":all(importlib.util.find_spec(name) for name in ("numpy","scipy","sklearn","PIL"))})
        if parsed.path in ("/api/places","/api/facilities","/api/activity","/api/future-poi") and not api_key():
            return self.reply(503,{"error":"未配置百度地图 AK。请在 web/.env.local 中设置 BAIDU_MAP_AK。"})
        if parsed.path=="/api/future-opportunities":
            try:
                result=build_opportunities()
            except Exception:
                return self.reply(503,{"error":"未来候选区数据暂不可用"})
            return self.reply(200,result)
        if parsed.path=="/api/future-poi":
            try:
                result=inspect_candidate(parse_qs(parsed.query).get("id",[""])[0])
            except ValueError as exc:
                return self.reply(400,{"error":str(exc)})
            except Exception:
                return self.reply(503,{"error":"现状 POI 暂不可用，可能是 AK 配额或网络限制。候选区预测仍可查看。"})
            return self.reply(200,result)
        if parsed.path=="/api/places":
            args=parse_qs(parsed.query)
            try:
                result=search_places(args.get("category",[""])[0],int(args.get("page",["0"])[0]))
            except ValueError as exc:
                return self.reply(400,{"error":str(exc)})
            except Exception:
                return self.reply(503,{"error":"地点检索暂不可用，请检查 AK 权限或网络"})
            return self.reply(200,result)
        if parsed.path=="/api/facilities":
            args=parse_qs(parsed.query)
            try:
                result=nearby_facilities(float(args.get("lon",[""])[0]),
                    float(args.get("lat",[""])[0]),int(args.get("radius",["1000"])[0]))
            except ValueError as exc:
                return self.reply(400,{"error":str(exc)})
            except Exception:
                return self.reply(503,{"error":"周边设施检索暂不可用，请检查 AK 权限或网络"})
            return self.reply(200,result)
        if parsed.path=="/api/activity":
            try:
                result=compare_activity_areas()
            except Exception:
                return self.reply(503,{"error":"商圈对比暂不可用，请检查地点服务或网络"})
            return self.reply(200,result)
        if parsed.path.startswith("/api/"):
            return self.reply(404,{"error":"接口不存在"})
        return super().do_GET()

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
            import sys
            sys.path.insert(0,str(ROOT.parent/"model"/"hotspot"))
            from region import calculate
            result=calculate(self.rfile.read(size))
        except ImportError:
            return self.reply(503,{"error":"区域预测依赖尚未安装，请运行 web/start.cmd 安装完整环境"})
        except (ValueError,KeyError,IndexError,TypeError,AttributeError,zipfile.BadZipFile,RuntimeError,OverflowError) as exc:
            return self.reply(422,{"error":str(exc)})
        finally:
            worker.release()
        self.reply(200,result)

if __name__=="__main__":
    try:
        server=ThreadingHTTPServer(("127.0.0.1",5186),partial(Handler,directory=str(ROOT/"dist")))
    except OSError as exc:
        print(f"Unable to start on 127.0.0.1:5186: {exc}",file=sys.stderr,flush=True)
        raise SystemExit(1)
    print("Ready: http://127.0.0.1:5186/",flush=True)
    server.serve_forever()


