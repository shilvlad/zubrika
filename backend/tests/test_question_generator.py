import unittest
from random import Random
from uuid import uuid4
from app.modules.assessment.generator import generate,grade,public_question,year_label

class GeneratorTests(unittest.TestCase):
    def test_questions(self):
        rows=[dict(id=uuid4(),type="event",title=f"Event {i}",description="Explanation",
                   semantic_revision=1,attributes={"year":1500+i//2}) for i in range(24)]
        result=generate(rows,rows,limit=10,rng=Random(42))
        self.assertEqual(len(result),10)
        self.assertEqual(len({q["knowledge_item_id"] for q in result}),10)
        byid={str(r["id"]):r for r in rows}
        titles={r["title"]:r["attributes"]["year"] for r in rows}
        for q in result:
            self.assertEqual(len(set(q["options"])),4)
            self.assertNotIn("correct_index",public_question(q))
            year=byid[q["knowledge_item_id"]]["attributes"]["year"]
            if q["direction"]=="year_to_event":
                self.assertEqual(sum(titles[o]==year for o in q["options"]),1)
            else:
                self.assertEqual(q["options"][q["correct_index"]],year_label(year))
        self.assertEqual(generate(rows[:1],rows[:1]),[])
    def test_grade(self):
        self.assertEqual([grade(n) for n in range(11)],[2,2,2,2,2,3,3,4,4,5,5])
    def test_duplicate_titles(self):
        rows=[dict(id=uuid4(),type="event",title="Duplicate" if i<2 else f"Event {i}",
                   description="x",semantic_revision=1,attributes={"year":i+1500}) for i in range(12)]
        self.assertEqual(generate(rows[:2],rows),[])
        self.assertEqual(year_label(-44),"44 год до н. э.")

    def test_types(self):
        terms=[dict(id=uuid4(),type="term",title=f"Term {i}",description=f"Definition {i}",semantic_revision=1,attributes={}) for i in range(12)]
        rows=generate(terms,terms,kind="term",limit=10,rng=Random(3))
        self.assertEqual(len(rows),10)
        for q in rows:
            self.assertEqual(len(set(q["options"])),4)
            self.assertEqual(q["direction"],"description_to_title")
        self.assertEqual(generate(terms,terms,kind="event"),[])
        self.assertEqual(generate(terms[:3],terms[:3],kind="all"),[])
        terms[1]["description"]=terms[0]["description"]
        self.assertEqual(generate(terms[:2],terms,kind="term"),[])
