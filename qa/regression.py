"""Run Django tests against a newly named, disposable test database."""
import json
import os
import sys
import uuid
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
os.environ["DJANGO_SETTINGS_MODULE"] = "myproject.settings"
import django
from django.conf import settings
from django.test.runner import DiscoverRunner

db = settings.DATABASES["default"]
engine = db["ENGINE"].split(".")[-1]
db["TEST"] = {"NAME": ("test_interior_" + uuid.uuid4().hex) if engine == "postgresql" else ":memory:"}
django.setup()


class EvidenceRunner(DiscoverRunner):
    def run_suite(self, suite, **kwargs):
        cases = []
        base = self.get_resultclass() or __import__("unittest").TextTestResult

        class EvidenceResult(base):
            def stopTest(self, test):
                failed = any(t == test for t, _ in self.failures + self.errors)
                skipped = any(t == test for t, _ in self.skipped)
                cases.append({"test": test.id(), "result": "FAIL" if failed else "BLOCKED" if skipped else "PASS"})
                super().stopTest(test)

        self.get_resultclass = lambda: EvidenceResult
        result = super().run_suite(suite, **kwargs)
        output = root / "qa/evidence/backend.json"
        output.parent.mkdir(exist_ok=True)
        output.write_text(json.dumps({"engine": engine, "tests": cases, "failures": len(result.failures),
                                      "errors": len(result.errors)}, indent=2), encoding="utf8")
        return result


if __name__ == "__main__":
    sys.exit(bool(EvidenceRunner(interactive=False).run_tests(sys.argv[1:])))
