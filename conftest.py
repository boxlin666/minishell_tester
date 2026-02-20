# tests/conftest.py

import pytest
import shutil
from pathlib import Path

# The path to your minishell executable.
# It's better to define it here so all tests can access it.
# We assume it's in the parent directory of the 'tests' folder.
MINISHELL_PATH = Path(__file__).parent.parent / "minishell"

@pytest.fixture(scope="session")
def minishell_exec():
    """
    A pytest fixture that checks if the minishell executable exists.
    'scope="session"' means this check runs only once per test session.
    """
    if not MINISHELL_PATH.is_file():
        # If the executable is not found, skip all tests and show an error message.
        pytest.fail(f"Minishell executable not found at '{MINISHELL_PATH}'. "
                    "Please compile your project first.")
    return str(MINISHELL_PATH)

@pytest.fixture
def tmp_test_dir(tmp_path, monkeypatch):
    """
    A fixture that creates a temporary directory for a test,
    and changes the current working directory into it.
    This is crucial for isolating tests that create files (like redirection tests).
    """
    # 'tmp_path' is a built-in pytest fixture that provides a temporary directory.
    # 'monkeypatch' is a pytest fixture for safely modifying classes, methods, etc.
    
    # Create a subdirectory for extra safety, though tmp_path is already unique.
    test_dir = tmp_path / "test_run"
    test_dir.mkdir()
    
    # Change the current working directory to our new temporary directory.
    monkeypatch.chdir(test_dir)
    
    # The 'yield' passes control to the test function.
    yield test_dir
    
    # Code after 'yield' is the cleanup phase.
    # pytest's tmp_path handles directory removal automatically,
    # so we don't need to manually delete it.