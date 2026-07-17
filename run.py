"""
Runner — same decoupling as before: modules talk ONLY via queue + datastore,
each runnable as its own process (and horizontally scalable per stage):

    python run.py job_finder scraper     # crawl on an interval
    python run.py job_finder ingester    # consumes raw_items
    python run.py job_finder informer    # consumes reports
    python run.py job_finder applier     # consumes directives
    python run.py job_finder all         # dev mode, one process

Requires: ANTHROPIC_API_KEY (or set MODEL= to another provider).
"""
from __future__ import annotations

import importlib
import sys
import threading
import time

from core.runtime import Runtime

POLL = 2.0


def consumer_loop(rt: Runtime, topic: str, handle):
    """Generic dequeue -> handle -> ack/nack loop shared by all consumers."""
    while True:
        msg = rt.queue.get(topic)
        if msg is None:
            time.sleep(POLL)
            continue
        try:
            handle(msg.payload)
            rt.queue.ack(msg)
        except Exception as e:
            print(f"[{topic}] failed {msg.id} (attempt {msg.attempts}): {e}")
            rt.queue.nack(msg, delay=min(60, 5 * msg.attempts))


def main():
    if len(sys.argv) < 3:
        print("usage: python run.py <agent_module> <scraper|ingester|informer|applier|all>")
        sys.exit(1)
    agent_name, which = sys.argv[1], sys.argv[2]
    spec = importlib.import_module(f"agents.{agent_name}").SPEC
    rt = Runtime.build(spec)

    # let agent tool modules reach the datastore (e.g. ecommerce save_order)
    mod = importlib.import_module(f"agents.{agent_name}")
    if hasattr(mod, "_STORE"):
        from core.datastore import Schema
        rt.store.register(Schema("orders", indexed=["status", "customer_phone"]))
        mod._STORE["ref"] = rt.store

    from graphs.scraper import build_scraper_graph
    from graphs.ingester import build_ingester_graph
    from graphs.informer import build_informer_graph
    from graphs.applier import build_applier

    runners = {
        "scraper": lambda: _scrape_loop(rt, build_scraper_graph(rt)),
        "ingester": lambda: consumer_loop(
            rt, "raw_items",
            lambda p: build_ingester_graph(rt).invoke({"item_id": p["item_id"]})),
        "informer": lambda: consumer_loop(
            rt, "reports",
            lambda p: build_informer_graph(rt).invoke({"report_id": p["report_id"]})),
        "applier": lambda: consumer_loop(
            rt, "directives",
            lambda p: build_applier(rt)(p["directive_id"])),
    }

    if which == "all":
        threads = [threading.Thread(target=fn, daemon=True) for fn in runners.values()]
        [t.start() for t in threads]
        [t.join() for t in threads]
    else:
        runners[which]()


def _scrape_loop(rt: Runtime, graph, interval: int = 3600):
    while True:
        started = time.time()
        try:
            out = graph.invoke({}, config={"recursion_limit": 200})
            print(f"[scraper] cycle done, {out.get('new_count', 0)} new items")
        except Exception as e:
            print(f"[scraper] cycle failed: {e}")
        time.sleep(max(0, interval - (time.time() - started)))


if __name__ == "__main__":
    main()
