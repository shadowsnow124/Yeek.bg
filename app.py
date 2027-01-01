"""Starts Yeek.bg and opens it in the browser. Double-click Yeek.bg.bat to run it."""
import http.client
import json
import sys
import threading
import webbrowser

PORT = 8765


def already_running() -> bool:
    try:
        connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
        connection.request("GET", "/api/hello")
        return json.load(connection.getresponse()).get("app") == "yeek.bg"
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False


def main(blocked=()):
    """blocked: models that are missing or damaged, which must not be used."""
    url = f"http://127.0.0.1:{PORT}/"
    open_browser = "--no-browser" not in sys.argv
    if already_running():
        print("Yeek.bg is already open.")
        if open_browser:
            webbrowser.open(url)
        return

    print("Starting Yeek.bg...", flush=True)
    from yeek.engine import Engine
    from yeek.server import make_server
    from yeek.worker import Worker

    worker, engine = Worker(), Engine()
    engine.blocked = blocked
    try:
        server = make_server(worker, engine, PORT)
    except OSError:
        if already_running():  # opened twice in a row, and the other copy was quicker
            print("Yeek.bg is already open.")
            if open_browser:
                webbrowser.open(url)
            return
        sys.exit(f"Another program is using port {PORT}. Close it, then start Yeek.bg again.")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if open_browser:
        webbrowser.open(url)
    if engine.device == "cpu":
        print("No supported NVIDIA card was found, so cut-outs will be slow. If you have one, update its driver.")
    print(f"Yeek.bg is running at {url}\nKeep this window open. Close it to quit.", flush=True)
    try:
        engine.prepare("quality")  # so the first photo doesn't wait for the model
    except Exception as error:
        # Not fatal: the first cut-out tries again and shows any problem on the page.
        print(f"The Quality model couldn't be loaded yet: {error}", flush=True)
    try:
        worker.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
