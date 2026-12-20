"""Start the local CodePilot demo; opening the page never starts a repair."""
from m5.server import Server

if __name__=='__main__':
    with Server() as server:
        print(f'CodePilot  http://{server.host}/  |  Ctrl+C 退出',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
