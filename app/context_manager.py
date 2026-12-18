
# app/context_manager.py

class ContextManager:
    def __init__(self, max_chars=5000):
        self.max_chars = max_chars
        self.evidence = {}

    def add(self, chunks):
        for chunk in chunks:
            source_id = chunk["source_id"]
            self.evidence[source_id] = chunk

    def build(self):
        selected = []
        used = 0

        for chunk in self.evidence.values():
            content = chunk["content"]
            size = len(content)

            if used + size > self.max_chars:
                continue

            selected.append(chunk)
            used += size

        return selected
