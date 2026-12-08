"""Local image demo with portable relative paths. No bundled personal API keys."""
import argparse,base64,io,json,mimetypes,threading,tempfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from PIL import Image,ImageOps
from pipeline import Pipeline,ROOT
from run_image import process

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8785);p.add_argument('--gpu',type=int,default=0);a=p.parse_args()
    app=Pipeline(a.gpu);lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,data,mime='application/json',status=200):
            if isinstance(data,dict):data=json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if self.path=='/':self.send((ROOT/'index.html').read_bytes(),'text/html; charset=utf-8');return
            parts=self.path.split('/')
            allowed={'source.png','removed.png','makeup.png','protected.png','target_crop.png','source_swap.png','makeup_swap.png','protected_swap.png','record.json','comparison.png'}
            if len(parts)==4 and parts[1]=='outputs' and len(parts[2])==32 and all(c in '0123456789abcdef' for c in parts[2]) and parts[3] in allowed:
                path=ROOT/'outputs'/parts[2]/parts[3]
                if path.is_file():self.send(path.read_bytes(),mimetypes.guess_type(path.name)[0] or 'application/octet-stream');return
            self.send_error(404)
        def do_POST(self):
            if self.path!='/api/run':self.send_error(404);return
            if not lock.acquire(blocking=False):self.send({'error':'Another job is running'},status=409);return
            try:
                length=int(self.headers.get('Content-Length',0))
                if not 0<length<35*1024*1024:raise ValueError('Invalid request size')
                data=json.loads(self.rfile.read(length))
                with tempfile.TemporaryDirectory() as tmp:
                    if data.get('use_samples'):
                        files={n:ROOT/'samples'/v for n,v in {'source':'source.jpg','style':'makeup_style.jpg','reference':'identity_reference.png','target':'swap_target.png'}.items()}
                    else:
                        files={}
                        for role,value in data.get('images',{}).items():
                            if role not in ['source','style','reference','target']:raise ValueError('Unknown image role')
                            raw=base64.b64decode(value,validate=True)
                            if len(raw)>8*1024*1024:raise ValueError('Each image must be below 8MB')
                            with Image.open(io.BytesIO(raw)) as im:
                                if im.width*im.height>20_000_000 or min(im.size)<128:raise ValueError('Invalid image dimensions')
                                path=Path(tmp)/(role+'.png');ImageOps.exif_transpose(im).convert('RGB').save(path);files[role]=path
                        if not {'source','style'}.issubset(files):raise ValueError('Source and makeup-style photos are required')
                    run=process(app,files['source'],files['style'],ROOT/'samples/default_bare.png',files.get('reference'),files.get('target'),bool(data.get('protect')),bool(data.get('swap')))
                    names=['source','removed','makeup','protected','source_swap','makeup_swap','protected_swap','target_crop']
                    self.send({'run_id':run.name,'images':{n:f'/outputs/{run.name}/{n}.png' for n in names if (run/f'{n}.png').exists()},'record':f'/outputs/{run.name}/record.json'})
            except Exception as e:self.send({'error':str(e)},status=400)
            finally:lock.release()
    print(f'Open http://{a.host}:{a.port}/',flush=True);ThreadingHTTPServer((a.host,a.port),Handler).serve_forever()

if __name__=='__main__':main()
