from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import List, Dict, Any
import uvicorn
import json

app = FastAPI(title="DnD World State Event Log")

# Global store for connected websockets
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

class WorldEvent(BaseModel):
    entity_id: str
    timestamp: int
    source: str
    event_type: str
    description: str
    changes: Dict[str, Any]

@app.post("/api/broadcast")
async def broadcast_event(event: WorldEvent):
    """Endpoint for the WorldStateManager to push logs."""
    await manager.broadcast(event.json())
    return {"status": "sent"}

@app.get("/")
async def get_dashboard():
    return HTMLResponse(content=html_content)

html_content = """
<!DOCTYPE html>
<html>
<head>
    <title>DnD World Log Server</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600&family=JetBrains+Mono&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg: #0a0a0f;
            --card-bg: rgba(255, 255, 255, 0.05);
            --accent: #bb86fc;
            --text: #e0e0e0;
            --success: #03dac6;
            --error: #cf6679;
            --warning: #fbc02d;
        }
        body {
            font-family: 'Outfit', sans-serif;
            background: var(--bg);
            color: var(--text);
            margin: 0;
            padding: 20px;
            display: flex;
            flex-direction: column;
            align-items: center;
            height: 100vh;
            overflow: hidden;
        }
        .header {
            width: 100%;
            max-width: 1200px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
            padding: 10px 0;
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
        }
        h1 { font-weight: 600; font-size: 1.5rem; letter-spacing: 1px; color: var(--accent); margin: 0; }
        .status { font-size: 0.8rem; display: flex; align-items: center; gap: 8px; }
        .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--error); transition: background 0.3s; }
        .dot.online { background: var(--success); box-shadow: 0 0 10px var(--success); }

        #log-container {
            width: 100%;
            max-width: 1200px;
            flex-grow: 1;
            overflow-y: auto;
            display: flex;
            flex-direction: column-reverse;
            gap: 12px;
            padding-right: 10px;
        }
        #log-container::-webkit-scrollbar { width: 4px; }
        #log-container::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.1); border-radius: 10px; }

        .log-entry {
            background: var(--card-bg);
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.05);
            border-radius: 12px;
            padding: 16px;
            animation: slideIn 0.3s ease-out;
            transition: transform 0.2s;
        }
        .log-entry:hover { transform: translateX(5px); border-color: rgba(255, 255, 255, 0.15); }

        .meta { display: flex; justify-content: space-between; font-size: 0.75rem; color: #888; margin-bottom: 8px; }
        .entity-id { color: var(--accent); font-family: 'JetBrains Mono', monospace; font-weight: bold; }
        .type { text-transform: uppercase; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.65rem; }
        .type.create { background: var(--success); color: #000; }
        .type.update { background: #3700b3; color: #fff; }
        .type.blocked { background: var(--error); color: #fff; }
        
        .desc { font-size: 0.95rem; margin-bottom: 10px; line-height: 1.4; }
        .changes { 
            font-family: 'JetBrains Mono', monospace; 
            font-size: 0.8rem; 
            background: rgba(0,0,0,0.3); 
            padding: 10px; 
            border-radius: 6px; 
            white-space: pre-wrap;
            color: #aaa;
        }

        @keyframes slideIn {
            from { opacity: 0; transform: translateY(20px); }
            to { opacity: 1; transform: translateY(0); }
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>🧭 DnD WORLD STATE LOGS</h1>
        <div class="status"><div id="status-dot" class="dot"></div> <span id="status-text">DISCONNECTED</span></div>
    </div>
    <div id="log-container"></div>

    <script>
        const logContainer = document.getElementById('log-container');
        const statusDot = document.getElementById('status-dot');
        const statusText = document.getElementById('status-text');

        function connect() {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

            ws.onopen = () => {
                statusDot.classList.add('online');
                statusText.innerText = 'LIVE MONITORING';
            };

            ws.onclose = () => {
                statusDot.classList.remove('online');
                statusText.innerText = 'RECONNECTING...';
                setTimeout(connect, 2000);
            };

            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                addLogEntry(data);
            };
        }

        function addLogEntry(data) {
            const div = document.createElement('div');
            div.className = 'log-entry';
            
            const time = new Date(data.timestamp * 1000).toLocaleTimeString();
            
            div.innerHTML = `
                <div class="meta">
                    <span>${time} | Source: <b>${data.source}</b></span>
                    <span class="type ${data.event_type.toLowerCase()}">${data.event_type}</span>
                </div>
                <div class="desc"><span class="entity-id">${data.entity_id}</span>: ${data.description}</div>
                ${Object.keys(data.changes).length > 0 ? `<div class="changes">${JSON.stringify(data.changes, null, 2)}</div>` : ''}
            `;
            
            logContainer.prepend(div);
            
            // Limit view to last 50 entries
            if (logContainer.children.length > 50) {
                logContainer.removeChild(logContainer.lastChild);
            }
        }

        connect();
    </script>
</body>
</html>
"""

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8001)
