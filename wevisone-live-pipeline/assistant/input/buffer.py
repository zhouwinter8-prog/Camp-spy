import queue

class FrameBuffer:

    def __init__(self):
        self.q = queue.Queue()
        self.closed = False
        self.dropped = 0

    def put(self, frame):
        if self.closed:
            return False
        self.q.put(frame)
        return True

    def take(self, timeout=0.1):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def clear(self):
        while True:
            try:
                self.q.get_nowait()
                self.dropped += 1
            except queue.Empty:
                return

    def close(self):
        self.closed = True

    def pending_count(self):
        return self.q.qsize()
