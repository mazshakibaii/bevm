"""Stand-in decoder for harness tests. It proves nothing about a real decoder.

argv: mode, answers (JSON map of txbytes to response), log of received lines.
"""
import json
import sys
import time


def main():
    mode, answers, log = sys.argv[1:]
    with open(answers, encoding="utf8") as f:
        want = json.load(f)
    for line in sys.stdin:
        with open(log, "a", encoding="utf8") as f:
            f.write(line)
        answer = want[json.loads(line)["txbytes"]]
        if mode == "hang":
            time.sleep(60)
        if mode == "omit":
            continue
        if mode == "crash":
            sys.exit(3)
        if mode == "garbage":
            print("not json")
            continue
        if mode == "generic":
            answer = {"status": "invalid", "error": "TransactionException.RLP_ERROR_EOF"}
        if mode == "joined":
            answer = {"status": "invalid", "error": "TransactionException.A|TransactionException.RLP_ERROR_EOF"}
        if mode == "unsupported":
            answer = {"status": "unsupported", "reason": "synthetic gap"}
        print(json.dumps(answer))
        if mode == "extra":
            print(json.dumps(answer))


if __name__ == "__main__":
    main()
