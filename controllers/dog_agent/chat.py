"""A small chat window in the browser for giving the robot instructions and following what it does.

start() serves the page on this computer only and opens it. say() posts a message from the robot, and
inbox() returns whatever the person has typed since the last call.
"""
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765
LOCK = threading.Lock()
MESSAGES = []
UNREAD = []

PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Robot dog chat</title>
<style>
*{box-sizing:border-box}
body{margin:0;height:100vh;display:flex;flex-direction:column;font:20px/1.35 -apple-system,"Segoe UI","Helvetica Neue",Helvetica,Arial,sans-serif;background:#0f1115;color:#f0f0f2}
header{padding:14px 22px;font-weight:600;border-bottom:1px solid #262a32;display:flex;justify-content:space-between}
header span{color:#e6b422;font-weight:500}
#log{flex:1;overflow-y:auto;padding:14px 22px}
.m{margin:0 0 12px;max-width:86%;width:fit-content;padding:10px 15px;border-radius:16px}
.you{margin-left:auto;background:#2b6cf6;color:#fff}
.robot{background:#2c2614;border:1px solid #b98f1a}
.move{font:600 18px/1.4 Menlo,Consolas,monospace;color:#f4c84a}
form{display:flex;gap:12px;padding:14px 22px;border-top:1px solid #262a32}
input{flex:1;min-width:0;padding:12px 16px;border-radius:14px;border:1px solid #3a404b;background:#181b21;color:#fff;font:inherit;outline:none}
input:focus{border-color:#2b6cf6}
button{padding:12px 22px;border-radius:14px;border:0;background:#2b6cf6;color:#fff;font:inherit;font-weight:600}
</style></head><body>
<header>Robot dog chat<span>Claude</span></header>
<div id="log"></div>
<form id="f"><input id="t" placeholder="Tell the robot what to do" autocomplete="off" autofocus><button>Send</button></form>
<script>
let seen=0;const log=document.getElementById('log'),box=document.getElementById('t');
function add(m){const d=document.createElement('div');d.className='m '+m.from;
 if(m.move){const c=document.createElement('div');c.className='move';c.textContent=m.move;d.appendChild(c);}
 d.appendChild(document.createTextNode(m.text));log.appendChild(d);log.scrollTop=log.scrollHeight;}
async function poll(){try{const j=await (await fetch('/log?since='+seen)).json();
 if(j.total<seen){log.replaceChildren();seen=0;}else{j.messages.forEach(add);seen=j.total;}}catch(e){}setTimeout(poll,300)}
poll();
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const v=box.value.trim();if(!v)return;box.value='';
 await fetch('/say',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:v})});};
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):                  # keep Webots' console quiet
        pass

    def answer(self, body, kind='application/json', code=200):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            self.answer(PAGE.encode(), 'text/html; charset=utf-8')
        elif self.path.startswith('/log?since='):
            since = int(self.path.split('=')[1])
            with LOCK:
                self.answer(json.dumps({'total': len(MESSAGES), 'messages': MESSAGES[since:]}).encode())
        else:
            self.answer(b'{}', code=404)

    def do_POST(self):
        # Only the page itself sends JSON, so another website can't slip the robot an instruction.
        if self.path != '/say' or self.headers.get('Content-Type') != 'application/json':
            return self.answer(b'{}', code=404)
        data = json.loads(self.rfile.read(int(self.headers.get('Content-Length', '0'))) or b'{}')
        text = str(data.get('text', ''))[:500]
        with LOCK:
            MESSAGES.append({'from': 'you', 'text': text})
            UNREAD.append(text)
        self.answer(b'{}')


def start():
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f'Chat window: http://localhost:{PORT}', flush=True)
    webbrowser.open(f'http://localhost:{PORT}')


def say(text, move=''):
    with LOCK:
        MESSAGES.append({'from': 'robot', 'move': move, 'text': text})


def inbox():
    with LOCK:
        new = UNREAD[:]
        UNREAD.clear()
    return new
