import socket
import threading
import time
import webbrowser
from app import app


def find_free_port(default=5050):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", default)) != 0:
            return default
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def open_browser(url):
    time.sleep(1.2)
    webbrowser.open(url)


if __name__ == "__main__":
    port = find_free_port(5050)
    url = f"http://127.0.0.1:{port}"
    threading.Thread(target=open_browser, args=(url,), daemon=True).start()
    print(f"ExpenseTrack is running at {url} (Close this window to exit)")
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
