import unittest
from zubrika_alerts import transition, REMINDER

class AlertsTest(unittest.TestCase):
    def test_sustained_failure_reminder_recovery(self):
        state, messages = {}, []
        def send(subject, detail): messages.append(subject)
        bad = {"health": (True, "failed")}
        transition(state,bad,0,send)
        transition(state,bad,179,send)
        self.assertEqual(messages,[])
        transition(state,bad,180,send)
        transition(state,bad,181,send)
        self.assertEqual(messages,["ALERT health"])
        transition(state,bad,180+REMINDER,send)
        transition(state,{"health":(False,"ok")},181+REMINDER,send)
        self.assertEqual(messages,["ALERT health","ALERT health","RECOVERY health"])
        self.assertEqual(state,{})
    def test_unknown_not_recovery(self):
        state={"cpu":{"since":0,"sent":600}}
        transition(state,{"metrics":(True,"stale")},700,lambda *a: self.fail())
        self.assertIn("cpu",state)
    def test_send_failure_is_not_marked_sent(self):
        state={"health":{"since":0}}
        def fail(*args): raise OSError()
        with self.assertRaises(OSError):
            transition(state,{"health":(True,"failed")},180,fail)
        self.assertNotIn("sent",state["health"])

if __name__ == "__main__":
    unittest.main()
