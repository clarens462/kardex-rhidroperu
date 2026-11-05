"""Start the deny policy before pytest/plugins/fixtures can import application code."""
import os
import sys

os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
import kardex_test_network
import pytest

if __name__=='__main__':
    raise SystemExit(pytest.main(['-p','kardex_test_network',*sys.argv[1:]]))
