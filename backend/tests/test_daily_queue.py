import unittest
from datetime import UTC,datetime,timedelta
from app.modules.learning.queue import day_window,classify,daily_selection

class QueueTests(unittest.TestCase):
    def test_timezone_and_dst(self):
        start,end,day=day_window(datetime(2026,3,29,12,tzinfo=UTC),"Europe/Helsinki")
        self.assertEqual(day,"2026-03-29")
        self.assertEqual(end-start,timedelta(hours=23))
    def test_order_and_quota(self):
        cards=[{"category":c} for c in ("changed","due","new","new","later_today","future")]
        self.assertEqual(daily_selection(cards,{"a"},2),cards[:3])
        self.assertEqual(daily_selection(cards,{"a","b"},2),cards[:2])
    def test_classify(self):
        now=datetime(2026,1,1,tzinfo=UTC)
        end=now+timedelta(days=1)
        state={"semantic_revision":1,"next_review_at":now+timedelta(hours=1)}
        self.assertEqual(classify(state,1,now,end),"later_today")
        self.assertEqual(classify(state,2,now,end),"changed")
        self.assertEqual(classify(None,1,now,end),"new")
        self.assertEqual(classify(state,1,end,end),"due")
