"""Makes calibre-web-test work with pytest, the workflow copies this file into its test folder."""
import traceback

import helper_func
import helper_ui
from _pytest.unittest import TestCaseFunction

# All optional requirements are installed, so the tests must not add and uninstall them for single classes
helper_func.add_dependency = helper_func.remove_dependency = lambda *args, **kwargs: None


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

check_element = helper_ui.ui_class.check_element_on_page.__func__


def check_element_on_page(cls, element, no_element=None, timeout=5):
    # Messages can appear after a restart of Calibre-Web, which takes longer if coverage is measured
    if element[1] in ("flash_success", "flash_danger") and timeout == 5:
        timeout = 20
    return check_element(cls, element, no_element, timeout)


helper_ui.ui_class.check_element_on_page = classmethod(check_element_on_page)
