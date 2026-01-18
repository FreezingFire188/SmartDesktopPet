import subprocess
import json
import threading
import time
import os
from typing import List, Dict, Any, Optional
from queue import Queue, Empty

class MCPClient:
    def __init__(self, name: str, command: str, args: List[str], env: Dict[str, str] = None):
        self.name = name
        self.command = command
        self.args = args
        self.env = env or os.environ.copy()
        self.process = None
        self.request_id = 0
        self.lock = threading.Lock()
        self.connected = False
        self.response_queues = {} # map id -> Queue
        self.reader_thread = None

    def connect(self):
        try:
            cmd = [self.command] + self.args
            # Ensure we don't pop up windows on Windows
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
            self.process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=self.env,
                bufsize=0, # Unbuffered
                startupinfo=startupinfo
            )
            
            # Start reader thread
            self.reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self.reader_thread.start()

            # Initialize handshake
            init_payload = {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "SmartPet", "version": "1.0"}
            }
            response = self.send_request("initialize", init_payload)
            
            if response:
                self.send_notification("notifications/initialized")
                self.connected = True
                print(f"MCP Server {self.name} connected.")
            else:
                print(f"Failed to initialize MCP Server {self.name}")

        except Exception as e:
            print(f"Error connecting to MCP Server {self.name}: {e}")

    def _reader_loop(self):
        while self.process and self.process.poll() is None:
            try:
                line = self.process.stdout.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                    
                try:
                    data = json.loads(line)
                    # Check if it is a response
                    if "id" in data and data["id"] in self.response_queues:
                        self.response_queues[data["id"]].put(data)
                    else:
                        # Log notifications or other messages
                        # print(f"[{self.name}] Notification: {line}")
                        pass
                except json.JSONDecodeError:
                    pass
            except Exception as e:
                print(f"Reader error: {e}")
                break

    def send_request(self, method: str, params: Dict[str, Any] = None, timeout=10) -> Optional[Dict[str, Any]]:
        if not self.process:
            return None

        with self.lock:
            self.request_id += 1
            req_id = self.request_id
            
            # Create a queue for this request
            q = Queue()
            self.response_queues[req_id] = q

        request = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params or {}
        }
        
        try:
            json_str = json.dumps(request)
            self.process.stdin.write(json_str + "\n")
            self.process.stdin.flush()
            
            # Wait for response
            try:
                response = q.get(timeout=timeout)
                if "error" in response:
                    print(f"MCP Error from {self.name}: {response['error']}")
                    return None
                return response.get("result")
            except Empty:
                print(f"Timeout waiting for response from {self.name} (id={req_id})")
                return None
            finally:
                with self.lock:
                    del self.response_queues[req_id]

        except Exception as e:
            print(f"Error sending request to {self.name}: {e}")
            return None

    def send_notification(self, method: str, params: Dict[str, Any] = None):
        if not self.process:
            return

        notification = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {}
        }
        try:
            json_str = json.dumps(notification)
            self.process.stdin.write(json_str + "\n")
            self.process.stdin.flush()
        except Exception as e:
            print(f"Error sending notification to {self.name}: {e}")

    def list_tools(self) -> List[Dict[str, Any]]:
        result = self.send_request("tools/list")
        if result and "tools" in result:
            return result["tools"]
        return []

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        params = {
            "name": name,
            "arguments": arguments
        }
        result = self.send_request("tools/call", params)
        if result:
            return result
        return None

    def close(self):
        if self.process:
            self.process.terminate()
