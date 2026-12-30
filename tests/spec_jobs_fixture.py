"""Exercise the test process boundary without starting another copy of the suite."""
from concurrent.futures import Future
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
from unittest.mock import patch

import arm_host


def choose(case, job_count):
    options = (None, "1", "2", "", "0", "-1", "3", "01", "1 ", "auto", "amd64")
    with patch.dict(os.environ):
        if case == 0:
            os.environ.pop("BLASTO_SPEC_JOBS", None)
        else:
            os.environ["BLASTO_SPEC_JOBS"] = options[case]
        try:
            jobs = job_count()
            assert jobs in (1, 2)
            return jobs
        except SystemExit as error:
            assert str(error) == "BLASTO_SPEC_JOBS must be 1 or 2"
            return 0


def reports(case, run_pair, measure_target):
    paths = [Path("first"), Path("second")]
    targets = ("amd64", "arm64")
    sent = []
    output = StringIO()

    def submit(function, work, cpu):
        assert function is measure_target and work == paths
        sent.append(cpu)
        result = Future()
        if cpu == "arm64" and case in (17, 24):
            result.set_exception(RuntimeError("fixture") if case == 17 else SystemExit(0))
        else:
            done = list(paths)
            name = cpu
            if cpu == "arm64":
                if case == 12:
                    name = "amd64"
                if case in (13, 19):
                    done.pop()
                if case == 14:
                    done[1] = done[0]
                if case == 15:
                    done.reverse()
                if case == 16:
                    done.append(Path("third"))
            result.set_result((name, done, cpu + "\n"))
        return result

    with patch("concurrent.futures.ProcessPoolExecutor") as pool, redirect_stdout(output):
        pool.return_value.__enter__.return_value.submit.side_effect = submit
        try:
            run_pair(paths)
        except RuntimeError as error:
            reasons = {17: "fixture", 24: "BlastoSpec worker exited before returning its results"}
            assert str(error) == reasons.get(case, "Incomplete BlastoSpec checks for arm64")
            assert not output.getvalue()
            value = int(case == 19)
        else:
            assert output.getvalue() == "amd64\narm64\n"
            value = len(sent)
        assert tuple(sent) == targets and pool.call_count == 1
        assert pool.call_args.kwargs["max_workers"] == 2
        assert pool.call_args.kwargs["mp_context"].get_start_method() == "spawn"
        return value


def worker(case, measure_target):
    cpu = "arm64" if case in (21, 22) else "amd64"
    paths = [Path("account-local.blastospec"), Path("fixture.blastospec")]
    calls = []

    def check(path, target, *, launches):
        calls.append((path, target, launches))
        if len(calls) == 2 and case in (18, 23):
            if case == 18:
                raise SystemExit(0)
            raise RuntimeError("fixture")
        print(path.stem)

    with patch.object(arm_host, "observe") as observe:
        with patch("os.uname") as uname:
            uname.return_value.machine = "aarch64" if case == 22 else "x86_64"
            try:
                name, done, output = measure_target(paths, cpu, check=check)
            except RuntimeError as error:
                assert len(calls) == 2
                if case == 18:
                    assert isinstance(error.__cause__, SystemExit) and error.__cause__.code == 0
                elif case == 23:
                    assert str(error) == "fixture"
                else:
                    raise
                return 0
            if case in (18, 23):
                raise AssertionError("Worker accepted a failed measurement")
    if cpu == "amd64":
        observe.assert_called_once_with(cpu)
    else:
        observe.assert_not_called()
    assert calls == [(paths[0], cpu, observe.return_value if cpu == "amd64" else None),
                     (paths[1], cpu, None)]
    assert name == cpu and done == paths and output == "account-local\nfixture\n"
    return 1


def measure(case, job_count, run_pair, measure_target):
    if not 0 <= case <= 24:
        raise AssertionError("Unknown process scenario")
    if case <= 10:
        return choose(case, job_count)
    if case in (18, 20, 21, 22, 23):
        return worker(case, measure_target)
    return reports(case, run_pair, measure_target)
