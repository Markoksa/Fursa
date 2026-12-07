import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fursa.pipeline import *
if __name__ == "__main__":
    data, report = build(os.path.join(os.path.dirname(__file__), "..", "site", "data.json"))
    print(report); print(len(data["items"]))
