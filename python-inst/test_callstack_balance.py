#!/usr/bin/env python3
"""Regression test for a real bug: a `return` nested inside if/for/while
(or an uncaught exception) skipped ProvenanceLogger.callstack.pop()
entirely, permanently corrupting the scope attribution of every
subsequent log line for the rest of the program.

Self-contained (stdlib only, no test framework dependency) to match this
project's own style -- there's no existing test suite to plug into.
Runs main.py as a real subprocess against real target files and
inspects the real logfile a real execution produces, rather than
asserting against the instrumenter's internal AST.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

CONDITIONAL_RETURN_TARGET = '''\
def check(x):
    if x > 0:
        return "positive"
    return "non-positive"

def after():
    y = 1
    return y

a = check(5)
b = after()
print(a, b)
'''

EXCEPTION_TARGET = '''\
def risky(x):
    if x < 0:
        raise ValueError("negative")
    return x * 2

def safe_after():
    return "done"

try:
    risky(-5)
except ValueError:
    pass
result = safe_after()
print(result)
'''


def run_case(source):
    with tempfile.TemporaryDirectory() as tmp:
        target = os.path.join(tmp, "target.py")
        inst = os.path.join(tmp, "target.inst.py")
        with open(target, "w") as f:
            f.write(source)

        subprocess.run(
            [sys.executable, os.path.join(HERE, "main.py"), "-i", target, "-o", inst],
            check=True, cwd=tmp,
        )
        subprocess.run([sys.executable, inst], check=True, cwd=tmp)

        logfile = os.path.join(tmp, "logfile")
        with open(logfile) as f:
            lines = f.readlines()
        return lines


def test_conditional_return_does_not_corrupt_callstack():
    lines = run_case(CONDITIONAL_RETURN_TARGET)
    callret_line = next(l for l in lines if "callret: check" in l)
    scope = callret_line.split(",")[3]
    assert scope == "__main__", (
        f"expected the log line right after check(5) returns to be scoped to "
        f"'__main__', got {scope!r} -- callstack.pop() was skipped for the "
        f"nested `return` inside the `if` block. Full log: {lines}"
    )
    print("PASS: conditional (nested) return keeps the callstack balanced")


def test_exception_does_not_corrupt_callstack():
    lines = run_case(EXCEPTION_TARGET)
    fn_start_lines = [l for l in lines if "fn_start" in l]
    safe_after_start = next(l for l in fn_start_lines if "safe_after" in l)
    scope = safe_after_start.split(",")[3]
    assert scope == "safe_after", (
        f"expected safe_after()'s own fn_start log to be scoped to itself, "
        f"got {scope!r} -- callstack.pop() was skipped when risky() raised "
        f"instead of returning. Full log: {lines}"
    )
    print("PASS: an uncaught exception inside a function keeps the callstack balanced")


if __name__ == "__main__":
    test_conditional_return_does_not_corrupt_callstack()
    test_exception_does_not_corrupt_callstack()
    print("All tests passed.")
