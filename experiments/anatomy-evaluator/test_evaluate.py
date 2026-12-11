#!/usr/bin/env python3
"""Benchmark integrity tests; fixtures do not validate anatomical knowledge."""
import tempfile
import unittest
from pathlib import Path

from evaluate import evaluate, load


def case(case_id="case-1", outcome="corretta"):
    return {
        "case_id": case_id,
        "question": "Domanda dimostrativa?",
        "student_answer": "Risposta dimostrativa.",
        "expected": {"correct": ["A"], "missing": [], "incorrect": [], "outcome": outcome},
    }


class BenchmarkIntegrityTests(unittest.TestCase):
    def test_false_correct_rate(self):
        gold = [case("one"), case("two"), case("three")]
        gold[0]["expected"] = {"correct": [], "missing": ["A"], "incorrect": [], "outcome": "errata"}
        gold[1]["expected"] = {"correct": ["A"], "missing": ["B"], "incorrect": [], "outcome": "parziale"}
        predictions = [case("one"), gold[1], case("three")]
        metrics = evaluate(gold, predictions)
        self.assertEqual(metrics["false_correct_count"], 1)
        self.assertEqual(metrics["non_correct_count"], 2)
        self.assertEqual(metrics["false_correct_rate"], 0.5)

    def test_false_correct_rate_undefined_without_negative_cases(self):
        metrics = evaluate([case()], [case()])
        self.assertIsNone(metrics["false_correct_rate"])
        self.assertEqual(metrics["non_correct_count"], 0)

    def test_matching_predictions(self):
        g = case()
        p = {"case_id": "case-1", "predicted": g["expected"]}
        metrics = evaluate([g], [p])
        self.assertEqual(metrics["outcome_accuracy"], 1.0)
        self.assertEqual(metrics["exact_concept_sets"], 1.0)
        self.assertTrue(metrics["case_id_verified"])

    def test_exact_concepts_ignore_case_and_punctuation(self):
        gold = case()
        prediction = case()
        prediction["expected"]["correct"] = ["a!"]
        metrics = evaluate([gold], [prediction])
        self.assertEqual(metrics["exact_concept_sets"], 1.0)

    def test_exact_concepts_still_detect_different_labels(self):
        gold = case()
        prediction = case()
        prediction["expected"]["correct"] = ["B"]
        metrics = evaluate([gold], [prediction])
        self.assertEqual(metrics["outcome_accuracy"], 1.0)
        self.assertEqual(metrics["exact_concept_sets"], 0.0)

    def test_rejects_swapped_predictions(self):
        gold = [case("one"), case("two")]
        predictions = [{"case_id": "two", "predicted": gold[1]["expected"]},
                       {"case_id": "one", "predicted": gold[0]["expected"]}]
        with self.assertRaisesRegex(ValueError, "case_id mismatch"):
            evaluate(gold, predictions)

    def test_rejects_missing_prediction_id(self):
        with self.assertRaisesRegex(ValueError, "missing prediction.case_id"):
            evaluate([case()], [{"predicted": case()["expected"]}])

    def test_rejects_duplicate_ids(self):
        with self.assertRaisesRegex(ValueError, "duplicate case_id"):
            evaluate([case(), case()], [case(), case()])

    def test_rejects_invalid_prediction_outcome(self):
        p = case()
        p["expected"]["outcome"] = "inventata"
        with self.assertRaisesRegex(ValueError, "invalid outcome"):
            evaluate([case()], [p])

    def test_rejects_missing_concept_field(self):
        p = case()
        del p["expected"]["incorrect"]
        with self.assertRaisesRegex(ValueError, "incorrect must be list"):
            evaluate([case()], [p])

    def test_rejects_empty_benchmark(self):
        with self.assertRaisesRegex(ValueError, "must contain examples"):
            evaluate([], [])

    def test_rejects_mismatched_echoed_question(self):
        g = case()
        p = case()
        p["question"] = "Altra domanda?"
        with self.assertRaisesRegex(ValueError, "question mismatch"):
            evaluate([g], [p])

    def test_legacy_rows_still_work(self):
        g = case()
        g.pop("case_id")
        p = {"predicted": g["expected"]}
        self.assertFalse(evaluate([g], [p])["case_id_verified"])

    def test_rejects_different_counts(self):
        with self.assertRaisesRegex(ValueError, "Different numbers"):
            evaluate([case(), case("two")], [case()])

    def test_rejects_inconsistent_gold_outcome(self):
        gold = case()
        gold["expected"]["missing"] = ["B"]
        with self.assertRaisesRegex(ValueError, "Gold row 1: concept lists inconsistent"):
            evaluate([gold], [case()])

    def test_rejects_inconsistent_prediction_outcome(self):
        prediction = case()
        prediction["expected"]["missing"] = ["B"]
        with self.assertRaisesRegex(ValueError, "Prediction row 1: concept lists inconsistent"):
            evaluate([case()], [prediction])

    def test_rejects_cross_field_overlap(self):
        prediction = case()
        prediction["expected"] = {
            "correct": ["A"], "missing": ["a!"], "incorrect": [], "outcome": "parziale"
        }
        with self.assertRaisesRegex(ValueError, "overlapping concept labels"):
            evaluate([case()], [prediction])

    def test_rejects_normalized_duplicate_concepts(self):
        prediction = case()
        prediction["expected"]["correct"] = ["A", "a!"]
        with self.assertRaisesRegex(ValueError, "duplicate/overlapping"):
            evaluate([case()], [prediction])

    def test_rejects_punctuation_only_concepts(self):
        for field in ("correct", "missing", "incorrect"):
            with self.subTest(field=field):
                gold = case()
                prediction = case()
                prediction["expected"][field].append("?!...")
                with self.assertRaisesRegex(ValueError, "empty normalized concept"):
                    evaluate([gold], [prediction])

    def test_rejects_underscore_only_concepts(self):
        for field in ("correct", "missing", "incorrect"):
            with self.subTest(field=field):
                gold = case()
                prediction = case()
                prediction["expected"][field].append("___")
                with self.assertRaisesRegex(ValueError, "empty normalized concept"):
                    evaluate([gold], [prediction])

    def test_rejects_empty_errata_labels(self):
        prediction = case()
        prediction["expected"] = {
            "correct": [], "missing": [], "incorrect": [], "outcome": "errata"
        }
        with self.assertRaisesRegex(ValueError, "concept lists inconsistent"):
            evaluate([case()], [prediction])

    def test_accepts_valid_partial_with_error(self):
        gold = case(outcome="parziale_con_errore")
        gold["expected"] = {
            "correct": ["A"], "missing": ["B"], "incorrect": ["C"],
            "outcome": "parziale_con_errore"
        }
        prediction = {"case_id": "case-1", "predicted": gold["expected"]}
        self.assertEqual(evaluate([gold], [prediction])["outcome_accuracy"], 1.0)

    def test_load_rejects_empty_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "empty.jsonl"
            path.write_text("\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no examples"):
                load(path)

    def test_load_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.jsonl"
            path.write_text("{broken}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid JSON"):
                load(path)


if __name__ == "__main__":
    unittest.main()
