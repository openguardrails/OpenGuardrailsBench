"""Loopback-only System One bridge for open checkpoint runtimes."""

import argparse
import json
import sys
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def load(runtime, checkpoint, device):
    if runtime == "lemon":
        sys.path.insert(0, str(checkpoint.resolve()))
        from model import DecisionModel

        engine = DecisionModel(str(checkpoint), device=device)
        return lambda data: engine.predict(**data)
    if runtime == "strands":
        from strands_decider.infer import load_engine
        from strands_decider.schema import SystemOneRequest

        engine = load_engine(str(checkpoint), device=device)

        def predict(data):
            return engine.evaluate(SystemOneRequest(**data)).model_dump()

        return predict
    sys.path.insert(0, str(checkpoint / "source/src"))
    from pplx_decider import Decider

    engine = Decider.from_pretrained(checkpoint, device=device, fast=False)

    def predict(data):
        for q in data["questions"].values():
            if q["type"] == "span":
                q["type"] = "locate"
                if not isinstance(data["state"], str):
                    data["state"] = json.dumps(
                        data["state"], ensure_ascii=False, separators=(",", ":")
                    )
        response = engine.decide(data)
        for a in response["answers"].values():
            if a["type"] == "locate":
                a["type"] = "span"
                for s in a["spans"]:
                    s["confidence"] = s.pop("score")
        return response

    return predict


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.reply(200, {"status": "ready", "model": args.checkpoint.name})

    def reply(self, status, result):
        body = json.dumps(result, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/v1/systemone":
            return self.send_error(404)
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if body["model"] != args.checkpoint.name:
                return self.reply(404, {"error": "Wrong checkpoint"})
            data = {"state": body["state"], "questions": body["questions"]}
            if args.runtime in ("strands", "lemon") and any(
                q["type"] == "span" for q in data["questions"].values()
            ):
                return self.reply(422, {"error": "Unsupported span"})
            self.reply(200, predict(data))
        except Exception:
            traceback.print_exc()
            self.reply(500, {"error": "Inference failed"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", choices=["pplx", "strands", "lemon"])
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    parser.add_argument("--port", type=int, default=18105)
    args = parser.parse_args()
    predict = load(args.runtime, args.checkpoint, args.device)
    HTTPServer.request_queue_size = 64
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
