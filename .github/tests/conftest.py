"""Runs calibre-web-test with pytest and without fixed waiting times. The workflow copies this file next to the tests."""
import os
import sys
import time
import traceback

import helper_ui
import pytest
from _pytest.unittest import TestCaseFunction
from selenium.common.exceptions import WebDriverException
from selenium.webdriver import Firefox
from selenium.webdriver.common.by import By

# Here an idle browser doesn't mean that the work in the background is finished
BACKGROUND = ("test_backup", "test_cli", "test_ebook_convert", "test_edit_books_metadata", "test_email", "test_embed",
              "test_kobo_sync_big", "test_limiter", "test_logging", "test_register", "test_socket", "test_systemd",
              "test_thumbnail", "test_updater", "test_user_load")
# These need the time to pass, e.g. for a limit of requests per minute
REAL_TIME = ("::test_kobo_limit", "::test_sync_invalid", "::test_pdf_reader", "::test_LDAP_fallback_Login")
IDLE = """
return document.readyState === 'complete' && !(window.jQuery && window.jQuery.active)
    && !document.getAnimations().some(a => a.playState === 'running' && a.effect.getComputedTiming().endTime !== Infinity)
"""
real_sleep = time.sleep
real_init = Firefox.__init__
current = {"driver": None, "test": ""}


def init(self, *args, **kwargs):
    real_init(self, *args, **kwargs)
    current["driver"] = self


def sleep(seconds):
    """Returns as soon as the browser is idle, the given time is the upper limit."""
    frame = sys._getframe(1)
    if seconds == 3 and frame.f_code.co_name == "wait_for_reboot" and frame.f_back.f_code.co_name == "startup":
        # There is no old process which has to stop first
        return None
    caller = os.path.basename(frame.f_code.co_filename)
    if current["driver"] is None or seconds < 0.5 or not caller.startswith(("test_", "helper_ui")) \
            or current["test"].startswith(BACKGROUND) or current["test"].endswith(REAL_TIME):
        return real_sleep(seconds)
    end, idle = time.monotonic() + seconds, 0
    while time.monotonic() < end and idle < 3:
        real_sleep(0.1)
        try:
            idle = idle + 1 if current["driver"].execute_script(IDLE) else 0
        except WebDriverException:
            idle = 0


def pytest_runtest_logstart(nodeid):
    current["test"] = nodeid


def pytest_sessionfinish(exitstatus):
    current["exit"] = int(exitstatus)


@pytest.hookimpl(trylast=True)
def pytest_unconfigure():
    # Some tests leave threads behind which would keep the process alive
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(current.get("exit", 1))


def collect(method, attribute):
    """The base class of the tests reads the lists of a unittest result, which pytest doesn't have."""
    original = getattr(TestCaseFunction, method)

    def add(self, testcase, info):
        text = info if isinstance(info, str) else "".join(traceback.format_exception(*info[:3]))
        self.__dict__.setdefault(attribute, []).append((testcase, text))
        original(self, testcase, info)

    setattr(TestCaseFunction, method, add)
    setattr(TestCaseFunction, attribute, ())


def check_element_on_page(cls, element, no_element=None, timeout=5):
    if element[1] in ("flash_success", "flash_danger"):
        # Several processes on one computer need more time until a message appears
        check_element(cls, (By.CSS_SELECTOR, "#flash_success, #flash_danger"), no_element, max(timeout, 10))
    return check_element(cls, element, no_element, timeout)


check_element = helper_ui.ui_class.check_element_on_page.__func__
helper_ui.ui_class.check_element_on_page = classmethod(check_element_on_page)
collect("addFailure", "failures")
collect("addError", "errors")
collect("addSkip", "skipped")
Firefox.__init__ = init
time.sleep = sleep
