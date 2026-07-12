import tempfile
import threading
import time
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from task_broker import TaskBroker


class FakeExecutor:
    def __init__(self, gate=None, order=None):
        self.gate = gate
        self.order = order if order is not None else []
        self.aborted = False

    def send_and_wait_stream(self, prompt):
        task_id = prompt.split("任务编号：", 1)[1].split("。", 1)[0]
        self.order.append(task_id)
        if self.gate:
            self.gate.wait(2)
        return "done"

    def abort_current_run(self):
        self.aborted = True
        if self.gate:
            self.gate.set()
        return True

    def cancel_current_request(self):
        return True

    def close(self):
        pass


class TaskBrokerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "tasks.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def wait_status(self, broker, task_id, status, timeout=3):
        end = time.time() + timeout
        while time.time() < end:
            if broker.get(task_id)["status"] == status:
                return
            time.sleep(0.02)
        self.fail(f"{task_id} did not reach {status}: {broker.get(task_id)}")

    def test_fifo(self):
        gate = threading.Event()
        order = []
        fake = FakeExecutor(gate, order)
        broker = TaskBroker(self.db, lambda: fake)
        a = broker.submit("a")["task_id"]
        b = broker.submit("b")["task_id"]
        broker.start()
        self.wait_status(broker, a, "running")
        self.assertEqual(broker.get(b)["queue_position"], 1)
        gate.set()
        self.wait_status(broker, b, "succeeded")
        self.assertEqual(order, [a, b])
        broker.stop()

    def test_cancel_current_keeps_queue(self):
        gate = threading.Event()
        fake = FakeExecutor(gate)
        broker = TaskBroker(self.db, lambda: fake)
        a = broker.submit("a")["task_id"]
        b = broker.submit("b")["task_id"]
        broker.start()
        self.wait_status(broker, a, "running")
        broker.cancel(current=True)
        self.wait_status(broker, a, "cancelled")
        self.wait_status(broker, b, "succeeded")
        self.assertTrue(fake.aborted)
        broker.stop()

    def test_cancel_all(self):
        gate = threading.Event()
        broker = TaskBroker(self.db, lambda: FakeExecutor(gate))
        a = broker.submit("a")["task_id"]
        b = broker.submit("b")["task_id"]
        broker.start()
        self.wait_status(broker, a, "running")
        cancelled = broker.cancel_all()["cancelled"]
        self.assertEqual(set(cancelled), {a, b})
        self.assertEqual(broker.get(b)["status"], "cancelled")
        broker.stop()

    def test_restart_marks_running_interrupted(self):
        broker = TaskBroker(self.db)
        task_id = broker.submit("a")["task_id"]
        with broker._connect() as conn:
            conn.execute("UPDATE tasks SET status='running' WHERE id=?", (task_id,))
        recovered = TaskBroker(self.db)
        self.assertEqual(recovered.get(task_id)["status"], "interrupted")

    def test_success_event_contains_result_not_generic_completion(self):
        events = []
        broker = TaskBroker(self.db, lambda: FakeExecutor(), on_event=events.append)
        task_id = broker.submit("a")["task_id"]
        broker.start()
        self.wait_status(broker, task_id, "succeeded")
        completed = [e for e in events if e.status == "succeeded"]
        self.assertEqual(completed[-1].message, "done")
        self.assertEqual(broker.get(task_id)["message"], "done")
        broker.stop()

    def test_waiting_user_can_resume(self):
        broker = TaskBroker(self.db)
        task_id = broker.submit("a")["task_id"]
        with broker._connect() as conn:
            conn.execute("UPDATE tasks SET status='running' WHERE id=?", (task_id,))
        broker.progress(task_id, "waiting_user", "confirm", "需要确认")
        out = broker.submit("同意", task_id=task_id)
        self.assertEqual(out["task_id"], task_id)
        self.assertEqual(broker.get(task_id)["status"], "queued")


if __name__ == "__main__":
    unittest.main()
