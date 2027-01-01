"""Runs calibre-web-test with pytest and without fixed waiting times. The workflow copies this file next to the tests."""
import json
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
REAL_TIME = ("::test_kobo_limit", "::test_sync_invalid", "::test_pdf_reader")
IDLE = """
return document.readyState === 'complete' && !(window.jQuery && window.jQuery.active)
    && !document.getAnimations().some(a => a.playState === 'running' && a.effect.getComputedTiming().endTime !== Infinity)
"""
# Seconds which a class needs to start Calibre-Web and the browser, and a test which isn't in durations.json
CLASS_START = 35
NEW_TEST = 30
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


def split(items, durations, parts):
    """Splits the tests into parts, without changing their order, so that the longest part is as short as possible."""
    def fill(limit):
        result, used, last = [[]], 0, None
        for item in items:
            duration = durations.get(item.nodeid, NEW_TEST)
            start = CLASS_START if duration and item.cls is not last else 0
            if result[-1] and used + start + duration > limit:
                result.append([])
                used, start = 0, CLASS_START if duration else 0
            result[-1].append(item)
            used += start + duration
            last = item.cls if duration else last
        return result

    limit = CLASS_START + max(durations.values())
    while len(fill(limit)) > parts:
        limit += 1
    return fill(limit)


def pytest_collection_modifyitems(config, items):
    if "TEST_PART" not in os.environ:
        return
    with open(os.environ["TEST_DURATIONS"]) as file:
        parts = split(items, json.load(file), int(os.environ["TEST_PARTS"]))
    part = int(os.environ["TEST_PART"])
    selected = parts[part] if part < len(parts) else []
    config.hook.pytest_deselected(items=[item for item in items if item not in selected])
    items[:] = selected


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
    result = check_element(cls, element, no_element, timeout)
    if result and not page_complete():
        # A click can get lost while the page is still loading
        end = time.monotonic() + 10
        while time.monotonic() < end and not page_complete():
            real_sleep(0.1)
        result = check_element(cls, element, no_element, timeout)
    return result


def page_complete():
    try:
        return current["driver"].execute_script("return document.readyState") == "complete"
    except WebDriverException:
        return True


def pytest_exception_interact(node):
    """Saves what the browser shows when a test fails."""
    try:
        name = os.path.join("outcome", node.name + time.strftime("-%H%M%S"))
        current["driver"].save_screenshot(name + ".png")
        with open(name + ".txt", "w") as file:
            file.write(current["driver"].current_url + "\n" + current["driver"].page_source)
    except Exception as ex:
        print("No screenshot of the failed test:", ex)


check_element = helper_ui.ui_class.check_element_on_page.__func__
helper_ui.ui_class.check_element_on_page = classmethod(check_element_on_page)
collect("addFailure", "failures")
collect("addError", "errors")
collect("addSkip", "skipped")
Firefox.__init__ = init
time.sleep = sleep
