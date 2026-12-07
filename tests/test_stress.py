import os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
import stress
class S(unittest.TestCase):
    def test_load_isolation_and_races(self):
        r = stress.run(40, 16); self.assertEqual(r["errors"], [], r)
if __name__ == "__main__": unittest.main()
