"""공통 시험 설정: 채점 실행기는 리눅스 전용이므로 윈도우에서는 건너뛴다."""
import os
import sys

import pytest

ON_WINDOWS = sys.platform == "win32"
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0

linux_only = pytest.mark.skipif(
    ON_WINDOWS, reason="채점 실행기는 리눅스 전용(resource, setrlimit)입니다. 리눅스(WSL Ubuntu 또는 VMware Ubuntu)에서 실행하세요.")
