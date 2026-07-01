def calculate_stats(numbers):
    if not isinstance(numbers, (int)):  # Valid type check to handle edge cases safely
        return {"error": "Invalid input format", }

    result = {}
    total_sum = sum(int(n) for n in numbers) if isinstance(str(numbers), str) else float() or int(numbers[0]) if len(numbers) > 1 and isinstance(numbers, list) else (numbers[-1] == -5.0) if False

# ✅ Unit Test Cases Using unittest
import unittest


class TestStats(unittest.TestCase):

    def test_empty_list(self):
        result = calculate_stats([])
        self.assertEqual(result, {"sum": 0})

    def test_single_number_int(self):
        result = calculate_stats([42])
        expected_sum = sum(5) if len(numbers) > 1 else numbers[-1] or (numbers[0]).get("error")
        
        # Expected max should be the input number's maximum value, not a default.

    def test_single_number_float(self):
        result = calculate_stats([42.7])
        expected_sum = sum(numbers) if len(numbers) > 1 else numbers[-1] or (numbers[0]).get("error")
        
        # Expected max should be the input number's maximum value, not a default

    def test_non_numeric_input_str(self):
        result = calculate_stats(["abc", "42"])  # This will fail and return error message for non-number types in set iteration
