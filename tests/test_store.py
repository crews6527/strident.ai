import json
import tempfile
import unittest
from pathlib import Path
from pcs_agent.storage import State
from pcs_agent.trace import Store


class StoreTests(unittest.TestCase):
    def test_state_crud(self):
        with tempfile.TemporaryDirectory() as folder:
            state = State(folder)
            state.save({"key": "value"})
            loaded = state.load()
            self.assertEqual(loaded["key"], "value")

    def test_trace_store(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            ident = store.create("test task")
            self.assertTrue(ident)
            store.update(ident, status="complete", reply="done")
            task = store.get(ident)
            self.assertEqual(task["status"], "complete")
            self.assertEqual(task["reply"], "done")

    def test_trace_store_list(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            store.create("task 1")
            store.create("task 2")
            tasks = store.tasks()
            self.assertEqual(len(tasks), 2)

    def test_trace_store_recover(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            ident = store.create("test")
            store.update(ident, status="running")
            store.recover()
            task = store.get(ident)
            self.assertEqual(task["status"], "interrupted")


if __name__ == "__main__":
    unittest.main()
