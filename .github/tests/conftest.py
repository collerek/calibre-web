"""Runs calibre-web-test with pytest and without fixed waiting times. The workflow copies this file next to the tests."""
import os
import sys
import time
import traceback

from _pytest.unittest import TestCaseFunction
from selenium.common.exceptions import WebDriverException
from selenium.webdriver import Firefox

# Here an idle browser doesn't mean that the work in the background is finished
BACKGROUND = ("test_backup", "test_cli", "test_ebook_convert", "test_email", "test_embed", "test_kobo_sync", "test_ldap",
              "test_limiter", "test_logging", "test_register", "test_socket", "test_systemd", "test_thumbnail",
              "test_updater", "test_user_load")
IDLE = """
return document.readyState === 'complete' && !(window.jQuery && window.jQuery.active)
    && !document.getAnimations().some(a => a.playState === 'running' && a.effect.getComputedTiming().endTime !== Infinity)
"""
real_sleep = time.sleep
real_init = Firefox.__init__
current = {"driver": None, "file": ""}


def init(self, *args, **kwargs):
    real_init(self, *args, **kwargs)
    current["driver"] = self


def sleep(seconds):
    """Returns as soon as the browser is idle, the given time is the upper limit."""
    caller = os.path.basename(sys._getframe(1).f_code.co_filename)
    if current["driver"] is None or seconds < 0.5 or not caller.startswith(("test_", "helper_ui")) \
            or current["file"].startswith(BACKGROUND):
        return real_sleep(seconds)
    end, idle = time.monotonic() + seconds, 0
    while time.monotonic() < end and idle < 3:
        real_sleep(0.1)
        try:
            idle = idle + 1 if current["driver"].execute_script(IDLE) else 0
        except WebDriverException:
            idle = 0


def pytest_runtest_logstart(nodeid):
    current["file"] = nodeid


def collect(method, attribute):
    """The base class of the tests reads the lists of a unittest result, which pytest doesn't have."""
    original = getattr(TestCaseFunction, method)

    def add(self, testcase, info):
        text = info if isinstance(info, str) else "".join(traceback.format_exception(*info[:3]))
        self.__dict__.setdefault(attribute, []).append((testcase, text))
        original(self, testcase, info)

    setattr(TestCaseFunction, method, add)
    setattr(TestCaseFunction, attribute, ())


collect("addFailure", "failures")
collect("addError", "errors")
collect("addSkip", "skipped")
Firefox.__init__ = init
time.sleep = sleep
