import unittest
from datetime import UTC,datetime,timedelta
from app.modules.learning.scheduler import review,configuration
class SchedulerTests(unittest.TestCase):
    def test_four_ratings_and_serialization(self):
        now=datetime(2026,1,1,tzinfo=UTC)
        for rating in range(1,5):
            before,after,due=review(None,rating,now)
            self.assertGreater(due,now)
            _,second,next_due=review(after,3,due+timedelta(seconds=1))
            self.assertGreater(next_due,due)
        self.assertTrue(configuration())
