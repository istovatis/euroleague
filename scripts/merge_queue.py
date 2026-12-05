#!/usr/bin/env python3
"""Git merge driver for publish/queue.json: merges two queues entry by entry (keyed by "story") instead of line by line.

Our jobs run at the same time (the Saturday routine kicks race, roundmap and crowds together) and each appends its
entry to the end of the queue, which git sees as a conflict on the same lines; the job's `git pull --rebase` then
failed and its post was never queued (crowds, 2026-12-05). With this driver both entries survive.

  git config merge.queue.driver "python3 scripts/merge_queue.py %O %A %B"   (every workflow sets it; .gitattributes
                                                                            maps publish/queue.json to it)
Rules, per story: added on one side -> kept; removed on one side (and unchanged on the other) -> removed; changed on
one side -> that change; changed on both -> "ours" (%A, the branch being merged into: upstream during a rebase),
except that "approved": true wins, so an approval is never lost. Sorted by "when", as publish_queue.py writes it.
Writes the result to %A and exits 0; exits 1 (a normal conflict) only if a file isn't valid JSON.
"""
import json
import sys


def load(path):
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    return {e["story"]: e for e in json.loads(text)} if text else {}


def main(base_path, ours_path, theirs_path):
    try:
        base, ours, theirs = load(base_path), load(ours_path), load(theirs_path)
    except (ValueError, KeyError):
        return 1
    merged = {}
    for story in list(ours) + [s for s in theirs if s not in ours]:
        o, t, b = ours.get(story), theirs.get(story), base.get(story)
        if o is None or t is None:  # on one side only: new there, or removed on the other side
            kept = o if o is not None else t
            if b is not None and kept == b:
                continue  # removed on the other side, untouched on this one
            merged[story] = kept
        elif o == t or t == b:
            merged[story] = o
        elif o == b:
            merged[story] = t
        else:
            merged[story] = dict(o, approved=bool(o.get("approved") or t.get("approved")))
    with open(ours_path, "w", encoding="utf-8") as f:
        json.dump(sorted(merged.values(), key=lambda e: e["when"]), f, indent=2, ensure_ascii=False)  # as publish_queue.save()
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
