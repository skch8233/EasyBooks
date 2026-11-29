import os


def pytest_sessionfinish(session, exitstatus):
    # Bank test cleanup runs once, in the xdist controller (or the single serial process), after ALL workers finish.
    # A session fixture would run in each xdist worker and wipe the other worker's TEST_Bank clients mid-run.
    if hasattr(session.config, "workerinput") or not os.environ.get("MONGO_URL"):
        return
    from bank_cleanup import cleanup
    cleanup()
