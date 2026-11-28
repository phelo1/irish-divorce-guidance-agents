"""JSONL trace: every orchestrator step, agent call and tool call is one line."""
import json, os, time, uuid


class Trace:
    def __init__(self, path=None, run_id=None):
        self.run_id = run_id or time.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.path = path
        self.events = []
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def log(self, agent, event, **data):
        rec = {"run_id": self.run_id, "seq": len(self.events), "ts": round(time.time(), 3),
               "agent": agent, "event": event, "data": data}
        self.events.append(rec)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec
