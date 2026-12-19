"""Loopback transport fixture: exercise a real URLSession (no cell or private backend)."""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query=urlparse(self.path)
        params=parse_qs(query.query)
        if params.get("lat")==["1.0"] and params.get("lon")==["2.0"] and query.path=="/predict":
            payload={"lat":1,"lon":2,"tower_id":None,"tower_lat":None,"tower_lon":None,"tower_distance_m":None,"baseline_dbm":None,"obstruction_count":0,"obstruction_penalty_db":0,"terrain_penalty_db":0,"terrain_max_intrusion_m":0,"predicted_dbm":None,"obstructions":[],"explanation":"No candidate transmitter.","model_version":"SL-link/2.0","status":"no_tower","buildings_checked":None,"terrain_samples_available":0,"terrain_samples_required":0,"link_budget":None,"evidence":["Missing data."]}
            data=json.dumps(payload).encode()
            self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
        elif query.path=="/redirect":
            self.send_response(302); self.send_header("Location","/must-not-follow"); self.end_headers()
        elif query.path=="/must-not-follow":
            self.send_response(500); self.end_headers()
        elif query.path=="/towers":
            self.send_response(503); self.end_headers()
        else: self.send_response(400); self.end_headers()
    def log_message(self, *_): pass
server=HTTPServer(("127.0.0.1",0), Handler)
Path(sys.argv[1]).write_text(str(server.server_port))
server.serve_forever()
