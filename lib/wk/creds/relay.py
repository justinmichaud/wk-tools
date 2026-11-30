"""The injector, inside a workspace's container on a machine off the tailnet: the container's own 127.0.0.1:<port>
relayed to the Unix socket the controller's tunnel forwards to the injector.

    python3 -I <wk home>/tools/lib/wk/creds/relay.py <port> <socket>

It is the container's first process. The container has a network namespace of its own, so its 127.0.0.1 is reached
by nothing outside it: another user of a shared machine cannot borrow the claude.ai login through it. The socket is
the login's alone (ssh makes it 0600). A connection with no socket behind it is closed: the tunnel is down.
Standard library only, and no import of wk: the container runs it from the mounted checkout of wk."""

import socket
import sys
import threading


def pump(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def serve(client, path):
    upstream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        try:
            upstream.connect(path)
        except OSError as e:
            sys.stderr.write("relay: %s: %s (the controller's tunnel is down)\n" % (path, e))
            return
        threading.Thread(target=pump, args=(upstream, client), daemon=True).start()
        pump(client, upstream)
    finally:
        client.close()
        upstream.close()


def listen(port):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", port))
    listener.listen(64)
    return listener


def accept(listener, path):
    while True:
        client, _ = listener.accept()
        threading.Thread(target=serve, args=(client, path), daemon=True).start()


def main(argv):
    accept(listen(int(argv[1])), argv[2])


if __name__ == "__main__":
    main(sys.argv)
