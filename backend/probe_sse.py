import json
import urllib.request

data = json.dumps({
    "query": "test",
    "file_filenames": [],
    "engine": "ollama",
    "model": None
}).encode('utf-8')

req = urllib.request.Request(
    'http://127.0.0.1:8000/api/project/1/chat/stream', 
    method='POST', 
    data=data,
    headers={'Content-Type': 'application/json'}
)
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        print('Status:', r.status)
        print('Content-Type:', r.headers.get('Content-Type'))
        chunks = []
        for i in range(20):
            chunk = r.read(8192)
            if not chunk:
                break
            decoded = chunk.decode('utf-8', errors='replace')
            chunks.append(decoded[:200])
        print('First chunks:', chunks[:5])
except Exception as e:
    print('Error:', type(e).__name__, ':', e)