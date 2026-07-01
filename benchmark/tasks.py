"""Test task definitions for the benchmark suite."""

BUGGY_FUNCTION = '''def calculate_stats(numbers):
    total = 0
    for n in numbers:
        total += n
    average = total / len(numbers)
    return {"sum": total, "average": average, "max": max(numbers)}
'''

TASKS = {
    "simple": {
        "name": "Hello World",
        "prompt": (
            "Create a Python file called hello.py that prints 'Hello, World!' "
            "and then run it to confirm the output."
        ),
        "complexity": "low",
    },
    "medium": {
        "name": "Two Sum",
        "prompt": (
            "Write a Python function called two_sum(nums, target) that finds two "
            "numbers in a list that sum to the target value and returns their indices. "
            "Save it to two_sum.py and run a quick test to verify it works."
        ),
        "complexity": "medium",
    },
    "complex": {
        "name": "Refactor + Unit Tests",
        "prompt": (
            f"Here is a buggy Python function:\n\n```python\n{BUGGY_FUNCTION}```\n\n"
            "Refactor it to handle edge cases (empty list, non-numeric input) and "
            "write unit tests for it using Python's unittest module. "
            "Save the fixed function to stats.py and the tests to test_stats.py, "
            "then run the tests."
        ),
        "complexity": "high",
    },
}
