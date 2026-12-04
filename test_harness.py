import json
import unittest
import lemma_sieve as ls

class HarnessTests(unittest.TestCase):
    def test_four_calls_and_audited_output(self):
        calls = []
        def model(prompt, seed, json_mode=False):
            calls.append((prompt, seed, json_mode))
            if not json_mode:
                return f"draft-{seed}"
            return json.dumps({"decision":"submit","body":r"Since \(2n\) is divisible by two, it is even."})
        self.assertIn("even",ls.solve("Prove that 2n is even for integers n.", model))
        self.assertEqual([c[1] for c in calls],[431,432,433,434])
        self.assertNotIn("draft-431",calls[1][0])
        self.assertTrue(all(marker in calls[3][0] for marker in ["draft-431","draft-432","draft-433"]))
    def test_abstention_and_invalid_response(self):
        for raw in ["{}", "{", '[]', '{"decision":"abstain","body":"maybe"}']:
            self.assertIsNone(ls.accepted(raw))
        self.assertIn(ls.ABSTENTION,ls.document(None))
    def test_allowed_math_and_disallowed_code(self):
        self.assertTrue(ls.safe_body(r"\begin{align*}a &= b \\ c &= d \end{align*}"))
        for s in [None,"",r"\input{other}",r"\begin{filecontents}x\end{filecontents}",r"\csname input\endcsname", "^^41",r"\begin{align*}x\end{proof}"]:
            self.assertFalse(ls.safe_body(s))
    def test_math_transport(self):
        expected = r"$a \times b = \frac{c}{d}$"
        self.assertEqual(ls.accepted(json.dumps({"decision":"submit","body":expected})), expected)
        self.assertEqual(ls.accepted(r'{"decision":"submit","body":"$a \times b = \frac{c}{d}$"}'), expected)
        self.assertEqual(ls.accepted(r'{"decision":"submit","body":"First.\nSecond."}'), "First.\nSecond.")
        self.assertIsNone(ls.accepted(r'{"decision":"submit","body":"\input{other}"}'))
if __name__ == "__main__":
    unittest.main()
