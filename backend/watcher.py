import os
import sys
import time
import argparse
import logging
import requests
import threading
import ctypes
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] WorkMindWatcher: %(message)s"
)
logger = logging.getLogger("workmind_watcher")

# ctypes Win32 calls setup
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

def get_active_window_info():
    """Retrieve foreground window title and process name using raw Windows Win32 APIs."""
    if os.name != 'nt':
        return "Unsupported OS", "process"
        
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None, None
        
    # Get title length and buffer
    length = user32.GetWindowTextLengthW(hwnd)
    title_buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, title_buf, length + 1)
    window_title = title_buf.value
    
    # Get PID
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    
    # Open process to get executable filename
    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_VM_READ = 0x0010
    h_process = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    
    process_name = "Unknown"
    if h_process:
        try:
            psapi = ctypes.windll.psapi
            path_buf = ctypes.create_unicode_buffer(512)
            if psapi.GetModuleFileNameExW(h_process, 0, path_buf, 512):
                process_name = os.path.basename(path_buf.value)
        except Exception:
            pass
        finally:
            kernel32.CloseHandle(h_process)
            
    return window_title, process_name


class WorkMindFileHandler(FileSystemEventHandler):
    """Handles file events and posts notifications to FastAPI with local 2-sec debouncing."""
    def __init__(self, api_url: str, token: str):
        self.api_url = api_url.rstrip('/')
        self.token = token
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        self.last_modified_cache = {}  # {path: float_timestamp}

    def _should_debounce(self, file_path: str) -> bool:
        """Returns True if the file was modified within the last 2 seconds."""
        now = time.time()
        last_time = self.last_modified_cache.get(file_path, 0)
        if now - last_time < 2.0:
            return True
        self.last_modified_cache[file_path] = now
        return False

    def _post_event(self, event_type: str, file_path: str):
        # Skip hidden files or system files
        if any(part.startswith('.') for part in file_path.replace('\\', '/').split('/')):
            return

        file_name = os.path.basename(file_path)
        payload = {
            "event_type": event_type,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "file_path": file_path,
            "file_name": file_name
        }
        
        try:
            res = requests.post(f"{self.api_url}/api/v1/activities/", json=payload, headers=self.headers)
            if res.status_code == 201:
                logger.info(f"Recorded file event: {event_type} on {file_name}")
            else:
                logger.debug(f"Event ignored or session inactive: {res.status_code}")
        except Exception as e:
            logger.error(f"Error posting file event to server: {e}")

    def on_created(self, event):
        if not event.is_directory:
            self._post_event("FILE_CREATED", event.src_path)

    def on_modified(self, event):
        if not event.is_directory:
            if not self._should_debounce(event.src_path):
                self._post_event("FILE_MODIFIED", event.src_path)

    def on_deleted(self, event):
        if not event.is_directory:
            self._post_event("FILE_DELETED", event.src_path)

    def on_moved(self, event):
        if not event.is_directory:
            self._post_event("FILE_RENAMED", event.dest_path)


class WorkMindDaemon:
    """Manages login, session polling, active app checking, and directory watching threads."""
    def __init__(self, api_url: str, email: str, password: str):
        self.api_url = api_url.rstrip('/')
        self.email = email
        self.password = password
        self.token = None
        self.headers = {}
        
        # State variables
        self.active_session_id = None
        self.active_project_path = None
        
        # Watcher objects
        self.observer = None
        self.running = False
        self.last_window_info = (None, None)

    def login(self) -> bool:
        """Authenticate user credentials to retrieve token."""
        logger.info(f"Attempting login for: {self.email}")
        try:
            payload = {"username": self.email, "password": self.password}
            res = requests.post(
                f"{self.api_url}/api/v1/auth/login",
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            if res.status_code == 200:
                self.token = res.json()["access_token"]
                self.headers = {"Authorization": f"Bearer {self.token}"}
                logger.info("Authentication successful.")
                return True
            else:
                logger.error(f"Authentication failed: {res.status_code} - {res.text}")
                return False
        except Exception as e:
            logger.error(f"Could not connect to authentication server: {e}")
            return False

    def sync_session_state(self):
        """Poll server to detect active session changes and schedule directory watchdogs."""
        try:
            res = requests.get(f"{self.api_url}/api/v1/sessions/", headers=self.headers)
            if res.status_code == 401:
                logger.warning("Token expired. Re-authenticating...")
                self.login()
                return

            if res.status_code != 200:
                logger.error(f"Failed to fetch sessions: {res.status_code}")
                return

            sessions = res.json()
            active_session = next((s for s in sessions if s["status"] == "ACTIVE"), None)

            if active_session:
                session_id = active_session["id"]
                project_id = active_session["project_id"]
                
                # If we've switched sessions or initialized one
                if self.active_session_id != session_id:
                    logger.info(f"Active session detected: ID {session_id}")
                    
                    # Fetch project details to get root path
                    proj_res = requests.get(f"{self.api_url}/api/v1/projects/{project_id}", headers=self.headers)
                    if proj_res.status_code == 200:
                        project = proj_res.json()
                        root_path = project.get("root_path")
                        
                        if root_path and os.path.exists(root_path):
                            self.stop_watcher()
                            self.start_watcher(root_path)
                            self.active_session_id = session_id
                            self.active_project_path = root_path
                        else:
                            logger.error(f"Project root path does not exist locally: {root_path}")
            else:
                # No active session is running (paused or ended)
                if self.active_session_id is not None:
                    logger.info("No active session detected. Pausing/Stopping watchers.")
                    self.stop_watcher()
                    self.active_session_id = None
                    self.active_project_path = None
                    
        except Exception as e:
            logger.error(f"Error checking session states: {e}")

    def start_watcher(self, path: str):
        """Configure and start watchdog observer thread."""
        logger.info(f"Starting directory watchdog at: {path}")
        handler = WorkMindFileHandler(self.api_url, self.token)
        self.observer = Observer()
        self.observer.schedule(handler, path=path, recursive=True)
        self.observer.start()

    def stop_watcher(self):
        """Stop watchdog observer thread cleanly."""
        if self.observer:
            logger.info("Stopping directory watchdog.")
            self.observer.stop()
            self.observer.join()
            self.observer = None

    def check_foreground_app(self):
        """Scan focused application window and report swaps during active session."""
        if not self.active_session_id:
            return

        try:
            title, process = get_active_window_info()
            if not title or not process:
                return

            current_window = (title, process)
            if current_window != self.last_window_info:
                self.last_window_info = current_window
                
                # Post application switch event
                payload = {
                    "event_type": "APP_SWITCHED",
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "application": title,
                    "process_name": process
                }
                
                requests.post(
                    f"{self.api_url}/api/v1/activities/", 
                    json=payload, 
                    headers=self.headers
                )
                logger.info(f"Focused application swapped: {process} (Title: '{title}')")
        except Exception as e:
            logger.debug(f"Error posting foreground focus event: {e}")

    def run(self):
        """Main service loop running state synchronization and application check threads."""
        if not self.login():
            logger.error("Initial login failed. Exiting.")
            return

        self.running = True
        logger.info("WorkMind AI background daemon is running. Polling active states...")
        
        last_sync_time = 0
        
        try:
            while self.running:
                now = time.time()
                
                # 1. Sync session status and directory watches every 3 seconds
                if now - last_sync_time >= 3.0:
                    self.sync_session_state()
                    last_sync_time = now
                
                # 2. Check focused foreground applications every 1 second
                self.check_foreground_app()
                
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Interrupt received. Stopping daemon...")
        finally:
            self.stop_watcher()
            logger.info("WorkMind AI background daemon stopped.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="WorkMind AI background activity tracking agent.")
    parser.add_argument("--url", default="http://localhost:8000", help="FastAPI Server URL")
    parser.add_argument("--email", required=True, help="User email address")
    parser.add_argument("--password", required=True, help="User login password")
    
    args = parser.parse_args()
    
    daemon = WorkMindDaemon(args.url, args.email, args.password)
    daemon.run()
