import asyncio
import httpx
import time
import sys
import json
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Dict, List

from src.validation.sandbox import execute_in_sandbox

CASES_FILE_PATH = Path(__file__).parent / "benchmark_cases.json"


@dataclass
class TestCase:
    name: str
    prompt: str
    expect_clarification: bool
    mock_vars: Dict[str, Any]
    expected_output: Any

    @classmethod
    def from_dict(cls, data: dict) -> "TestCase":
        return cls(
            name=data["name"],
            prompt=data["prompt"],
            expect_clarification=data["expect_clarification"],
            mock_vars=data["mock_vars"],
            expected_output=data["expected_output"]
        )


class BenchmarkRunner:
    def __init__(self, api_url: str = "http://localhost:8080/generate"):
        self.api_url = api_url
        self.passed = 0
        self.total_time = 0.0
        self.test_cases: List[TestCase] = []

    def load_test_cases(self) -> None:
        if not CASES_FILE_PATH.exists():
            print(f"[ERROR] Test cases file not found: {CASES_FILE_PATH}")
            sys.exit(1)
            
        try:
            with open(CASES_FILE_PATH, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                self.test_cases = [TestCase.from_dict(item) for item in raw_data]
            print(f"[INFO] Successfully loaded {len(self.test_cases)} test cases from JSON.")
        except Exception as e:
            print(f"[ERROR] Failed to parse JSON test cases: {str(e)}")
            sys.exit(1)

    async def run(self) -> None:
        self.load_test_cases()
        
        print("=" * 80)
        print("STARTING ADVANCED E2E BENCHMARK")
        print("=" * 80)

        async with httpx.AsyncClient(timeout=300.0) as client:
            for idx, tc in enumerate(self.test_cases, 1):
                await self._run_test_case(client, idx, tc)

        self._print_summary()

    async def _run_test_case(self, client: httpx.AsyncClient, idx: int, tc: TestCase) -> None:
        print(f"\n[TEST {idx}/{len(self.test_cases)}] {tc.name}")
        print(f"Prompt: {tc.prompt}")

        start_time = time.time()
        try:
            response = await client.post(self.api_url, json={"prompt": tc.prompt})
            elapsed = time.time() - start_time
            self.total_time += elapsed

            if response.status_code != 200:
                print(f"[FAIL] API Error (HTTP {response.status_code}): {response.text}")
                return

            code = response.json().get("code", "")
            is_clarification = "-- [SYSTEM CLARIFICATION]" in code

            if tc.expect_clarification:
                if is_clarification:
                    print(f"[PASS] System correctly requested clarification. ({elapsed:.2f}s)")
                    self.passed += 1
                else:
                    print("[FAIL] Expected clarification, but received code.")
                    print(f"Generated Code:\n{code}")
                return

            if is_clarification:
                print("[FAIL] System requested clarification, but code generation was expected.")
                print(f"Response:\n{code}")
                return

            sandbox_result = execute_in_sandbox(
                lua_code=code,
                mock_vars=tc.mock_vars,
                expected_output=tc.expected_output
            )

            if not sandbox_result.success:
                print("[FAIL] Sandbox Runtime Error")
                print(f"Error Details: {sandbox_result.error}")
                print(f"Generated Code:\n{code}")
            elif not sandbox_result.output_matches:
                print("[FAIL] Logic Error (Output Mismatch)")
                print(f"Expected: {tc.expected_output}")
                print(f"Actual:   {sandbox_result.result}")
                print(f"Generated Code:\n{code}")
            else:
                print(f"[PASS] Execution successful. Output matched expected. ({elapsed:.2f}s)")
                self.passed += 1

        except Exception as e:
            print(f"[ERROR] Unhandled exception during test execution: {str(e)}")


    def _print_summary(self) -> None:
        print("\n" + "=" * 80)
        print("BENCHMARK SUMMARY")
        print("=" * 80)
        print(f"Total Tests: {len(self.test_cases)}")
        print(f"Passed:      {self.passed}")
        print(f"Failed:      {len(self.test_cases) - self.passed}")
        
        avg_time = self.total_time / len(self.test_cases) if self.test_cases else 0
        print(f"Avg Latency: {avg_time:.2f}s per request")
        
        if self.passed == len(self.test_cases):
            print("\nSTATUS: SUCCESS")
        else:
            print("\nSTATUS: FAILURE")
            sys.exit(1)


if __name__ == "__main__":
    runner = BenchmarkRunner()
    asyncio.run(runner.run())