#!/usr/bin/env python3

import subprocess
import time
import os
import sys
import argparse
import re

# --- 1. Color Output (No change needed) ---
class Colors:
    """ANSI escape codes for terminal colors"""
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'

    @staticmethod
    def print(color, message):
        """Prints a colored message"""
        print(f"{color}{message}{Colors.END}")

# --- 2. Configuration & Test Suites (No change needed) ---

# Default configuration (can be overridden by command-line args)
DEFAULT_MINISHELL_PATH = "./minishell"
DEFAULT_VALGRIND_LOG = "valgrind_report.txt"
DEFAULT_TIMEOUT = 10.0
SUPPRESSION_FILE = "readline.supp" # Common suppression file for 42 projects

# Define multiple test suites
TEST_SUITES = {
    "default": [
        "ls -l",
        "echo 'hello' > outfile",
        "cat < outfile",
        "echo ' world' >> outfile",
        "cat < outfile | wc -l",
        "ls | wc -w | wc -l",
        "cat < non_existent_file", # Test error handling
        "cat < outfile > outfile2",
        "> outfile", # Truncate outfile
        "cat < existing_file_to_truncate", # Test file created by clean_logs
        "exit" # Ensure minishell exits
    ],
    "heredoc": [
        "cat << EOF\nhello\nworld\nEOF",
        "cat << 'EOF' | wc -c\n$USER\nEOF", # Test no expansion
        "cat << EOF | grep 1\nline1\nline2\nEOF",
        "exit"
    ],
    "pipes": [
        "echo a b c | wc -w",
        "ls | grep 'Makefile' | wc -l",
        "cat < existing_file_to_truncate | grep 'delete' > outfile",
        "cat < outfile",
        "exit"
    ],
    "errors": [
        "cd /non/existent/path",
        "cat < non_existent_file",
        "ls non_existent_dir",
        "a_command_that_does_not_exist",
        "export 1VAR=fail",
        "| ls",
        "echo >",
        "exit"
    ],

    # --- (New Suite) Tests for built-in commands ---
    "builtins": [
        # Test echo (simple, -n flag, multiple flags, no args)
        "echo hello world",
        "echo -n no newline",
        "echo -n -n -n multiple flags",
        "echo", # Test no args

        # Test cd and pwd (absolute, relative, errors, and HOME)
        "pwd", # Initial directory
        "mkdir -p /tmp/ms_test_dir", # Setup a test directory
        "cd /tmp/ms_test_dir",
        "pwd", # Should show /tmp/ms_test_dir
        "cd ..",
        "pwd", # Should show /tmp
        "rmdir /tmp/ms_test_dir", # Cleanup
        "cd /non/existent/path", # Error case
        "pwd", # Should be unchanged
        "cd", # Go home (if HOME is set)
        "pwd", # Check home directory

        # Test export and env
        "export MY_VAR=Hello",
        "export MY_VAR2=World",
        "env | grep MY_VAR",
        "env | grep MY_VAR2",
        "export", # List all env vars (should be sorted)
        "export A=1 B=2 C=3", # Multiple assignments
        "env | grep A",
        "export INVALID-VAR=test", # Invalid identifier
        "export 1WRONG=test", # Invalid identifier (starts with number)
        "env", # Show all

        # Test unset
        "export TO_DELETE=123",
        "env | grep TO_DELETE", # Verify it exists
        "unset TO_DELETE",
        "env | grep TO_DELETE", # Verify it's gone
        "unset 1WRONG", # Invalid identifier
        "unset PATH", # Unset a critical variable
        "env | grep PATH", # Should be gone

        "exit" # End suite
    ],
    # --- (End of New Suite) ---

    "bonus": [
        # --- 1. 逻辑运算符 (&&, ||) ---
        "echo A && echo B",
        "/bin/false || echo C",
        "/bin/false && echo 'SHOULD_NOT_PRINT'", # 测试 && 短路
        "echo 'SHOULD_PRINT' || echo 'SHOULD_NOT_PRINT'", # 测试 || 短路

        # (新增) 测试 Builtin 和重定向的短路 (关键的泄露点)
        "cd /no/such/dir && echo 'NOT_PRINTED'", # Builtin 失败短路
        "cd /no/such/dir || echo 'CD_FAILED'", # Builtin 失败继续
        "/bin/false && (ls | wc -l > outfile_bonus_leak)", # 必须短路，不能创建文件或启动进程
        "echo A > outfile_A && echo B > outfile_B", # 逻辑与重定向结合

        # --- 2. 子 Shell (...) ---
        "(echo 'hello from subshell')",
        "(ls -l | wc -l)", # 在子 shell 中执行管道
        "(echo 'subshell redir' > outfile_bonus)", # 在子 shell 中执行重定向

        # (新增) 测试子 shell 的隔离性 (关键)
        "(export A=1; echo \"A is $A\") && echo \"A is $A\"", # A 必须为空
        "(cd /tmp) && pwd", # pwd 必须是原始目录
        "( ( (echo 'deep nesting') ) )", # 深度嵌套

        # --- 3. 嵌套和组合 (AST 压力测试) ---
        "(echo A && (echo B || echo C))",
        "(/bin/false || echo A) | (grep A && echo B)",

        # --- 4. 语法错误 (测试解析器清理) ---
        "echo A &&", # 测试未完成的 AND
        "echo A || | echo B", # 测试管道和 OR 的错误组合
        "(echo A", # 测试未闭合的括号
        # (新增) 更多语法错误
        "echo A && && echo B", # 双重操作符
        ")", # 意外的 token
        "((echo A)", # 嵌套不匹配

        # --- 5. 通配符 (Wildcard) ---
        "echo *", # 测试通配符扩展和 argv 的清理
        # (新增) 更多通配符测试
        "echo \"*\"", # 引号内的 * 不应扩展
        "echo M*efile", # 部分匹配 (假设 Makefile 存在)
        "echo no_such_file*", # 无匹配 (应打印 "no_such_file*")
        "echo .* *", # 隐藏文件和普通文件

        "exit"
    ],

    # --- (已修改) 'all' 套件现在也包含所有新的 bonus 和 builtin 测试 ---
    "all": [
        # --- Mandatory part ---
        "ls -l",
        "echo 'hello' > outfile",
        "cat < outfile",
        "echo ' world' >> outfile",
        "cat < outfile | wc -l",
        "ls | wc -w | wc -l",
        "cat < non_existent_file",
        "cat < outfile > outfile2",
        "> outfile",
        "cat < existing_file_to_truncate",
        "cat << EOF\nhello\nworld\nEOF",
        "cat << 'EOF' | wc -c\n$USER\nEOF",
        "cat << EOF | grep 1\nline1\nline2\nEOF",
        "echo a b c | wc -w",
        "ls | grep 'Makefile' | wc -l",
        "cat < existing_file_to_truncate | grep 'delete' > outfile",
        "cat < outfile",
        "cd /non/existent/path",
        "ls non_existent_dir",
        "a_command_that_does_not_exist",
        "export 1VAR=fail",
        "| ls",
        "echo >",

        # --- (New) Added Built-in Tests ---
        "echo hello world",
        "echo -n no newline",
        "echo -n -n -n multiple flags",
        "echo",
        "pwd",
        "mkdir -p /tmp/ms_test_dir",
        "cd /tmp/ms_test_dir",
        "pwd",
        "cd ..",
        "pwd",
        "rmdir /tmp/ms_test_dir",
        # "cd /non/existent/path", # Note: Already in 'errors' section
        "pwd", # Check that pwd after failed cd is unchanged
        "cd",
        "pwd",
        "export MY_VAR=Hello",
        "export MY_VAR2=World",
        "env | grep MY_VAR",
        "export",
        "export A=1 B=2 C=3",
        "env | grep A",
        "export INVALID-VAR=test",
        # "export 1WRONG=test", # Note: Already in 'errors' section as 'export 1VAR=fail'
        "env",
        "export TO_DELETE=123",
        "env | grep TO_DELETE",
        "unset TO_DELETE",
        "env | grep TO_DELETE",
        "unset 1WRONG", # Test unset with invalid identifier
        "unset PATH",
        "env | grep PATH",
        # --- (End of New Built-in Tests) ---

        # --- Bonus part (包含新增的) ---
        "echo A && echo B",
        "/bin/false || echo C",
        "/bin/false && echo 'SHOULD_NOT_PRINT'",
        "echo 'SHOULD_PRINT' || echo 'SHOULD_NOT_PRINT'",
        "cd /no/such/dir && echo 'NOT_PRINTED'",
        "cd /no/such/dir || echo 'CD_FAILED'",
        "/bin/false && (ls | wc -l > outfile_bonus_leak)",
        "echo A > outfile_A && echo B > outfile_B",
        "(echo 'hello from subshell')",
        "(ls -l | wc -l)",
        "(echo 'subshell redir' > outfile_bonus)",
        "(export A=1; echo \"A is $A\") && echo \"A is $A\"",
        "(cd /tmp) && pwd",
        "( ( (echo 'deep nesting') ) )",
        "(echo A && (echo B || echo C))",
        "(/bin/false || echo A) | (grep A && echo B)",
        "echo A &&",
        "echo A || | echo B",
        "(echo A",
        "echo A && && echo B",
        ")",
        "((echo A)",
        "echo *",
        "echo \"*\"",
        "echo M*efile",
        "echo no_such_file*",
        "echo .* *",

        # --- Final exit ---
        "exit"
    ]
}
# --- Helper Functions (No change needed) ---

def clean_logs(log_file):
    """Cleans up old log and test files before the test."""
    Colors.print(Colors.BLUE, f"🧹 Cleaning up old files...")

    # Clean up log
    if os.path.exists(log_file):
        os.remove(log_file)

    # --- (修改) 添加 bonus 测试创建的文件 ---
    # Clean up files that might be created by any suite
    test_files = [
        "outfile",
        "outfile2",
        "existing_file_to_truncate",
        "outfile_bonus" # (新增)
    ]
    for f in test_files:
        if os.path.exists(f):
            os.remove(f)

    # Re-create 'existing_file_to_truncate' for testing
    try:
        with open("existing_file_to_truncate", "w") as f:
            f.write("delete me")
    except IOError as e:
        Colors.print(Colors.YELLOW, f"   Warning: Could not create test file: {e}")


def run_tests(minishell_path, log_file, timeout, commands):
    """Starts minishell with Valgrind and feeds it all commands at once."""

    valgrind_command = [
        "valgrind",
        "--leak-check=full",
        "--show-leak-kinds=all",
        "--track-fds=yes",
        "--trace-children=yes",
    ]

    if os.path.exists(SUPPRESSION_FILE):
        valgrind_command.append(f"--suppressions={SUPPRESSION_FILE}")
    else:
        Colors.print(Colors.YELLOW, f"   Warning: Suppression file not found '{SUPPRESSION_FILE}'.")
        Colors.print(Colors.YELLOW, "   The Valgrind report may include 'still reachable' leaks from Readline/system libraries.")

    valgrind_command.append(minishell_path)

    Colors.print(Colors.BLUE, f"🚀 Starting '{minishell_path}'...")
    Colors.print(Colors.BLUE, f"   Valgrind report will be captured to '{log_file}'")

    # Join all commands into a single string separated by newlines
    all_commands = "\n".join(commands) + "\n"

    print("   Sending the following commands in non-interactive mode:")
    print("--- Begin Commands ---")
    print(all_commands.strip())
    print("---- End Commands ----")

    stdout_data = ""
    stderr_data = "" # Valgrind's report will be here

    try:
        process = subprocess.Popen(
            valgrind_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, # Capture stderr
            text=True,
            encoding='utf-8',
            errors='ignore'
        )

        # communicate() captures stdout and stderr
        stdout_data, stderr_data = process.communicate(
            input=all_commands,
            timeout=timeout
        )

        Colors.print(Colors.GREEN, "✅ Minishell process finished.")

    except FileNotFoundError:
        Colors.print(Colors.RED, f"❌ Error: Could not find '{minishell_path}'.")
        Colors.print(Colors.RED, "   Did you compile your project? (Please run 'make')")
        return False
    except subprocess.TimeoutExpired:
        Colors.print(Colors.RED, f"❌ Error: Minishell timed out after {timeout}s.")
        Colors.print(Colors.RED, "   Your shell might be stuck in an infinite loop.")
        process.kill()
        stdout_data, stderr_data = process.communicate()
    except Exception as e:
        Colors.print(Colors.RED, f"❌ An unexpected startup error occurred: {e}")
        return False
    finally:
        # Immediately print STDERR (Valgrind Report)
        if stderr_data:
            print(f"\n--- Process STDERR (Valgrind Report / Minishell Errors) ---")
            print(stderr_data.strip())
            print("----------------------------------------------------------\n")
        else:
            print("\n--- Process STDERR (Empty) ---")

        # --- (已修改) ---
        # Write captured stderr (Valgrind report) AND commands to the file
        try:
            with open(log_file, 'w', encoding='utf-8') as f:
                # 在写入 Valgrind 报告前，先写入执行的命令
                f.write("=" * 80 + "\n")
                f.write(f" EXECUTED TEST SUITE COMMANDS (Suite: {sys.argv[sys.argv.index('-s') + 1] if '-s' in sys.argv else 'default'}):\n")
                f.write("=" * 80 + "\n")
                f.write(all_commands) # all_commands 已经包含了换行符
                f.write("\n" + "=" * 80 + "\n")
                f.write(" VALGRIND STDERR REPORT (see below):\n")
                f.write("=" * 80 + "\n\n")

                # 写入 Valgrind 的实际输出
                f.write(stderr_data)

            Colors.print(Colors.BLUE, f"   Commands and Valgrind report saved to '{log_file}'")
        except IOError as e:
            Colors.print(Colors.YELLOW, f"   Warning: Could not write Valgrind log file: {e}")
        # --- (修改结束) ---

    return True


def analyze_report(log_file, minishell_path):
    """Parses the Valgrind log file for FD and memory leaks."""

    Colors.print(Colors.BLUE, f"\n🔬 Analyzing Valgrind log: '{log_file}'...")

    if not os.path.exists(log_file):
        Colors.print(Colors.RED, "❌ Error: Valgrind log file was not created.")
        return False

    log_content = ""
    try:
        with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
            log_content = f.read()
    except IOError as e:
        Colors.print(Colors.RED, f"❌ Error: Could not read log file '{log_file}': {e}")
        return False

    if not log_content:
        Colors.print(Colors.YELLOW, "🟡 Warning: Log file is empty. Minishell or Valgrind may have crashed.")
        return False

    # Check for segfaults, etc.
    if "Invalid read" in log_content or "Invalid write" in log_content or "segmentation fault" in log_content:
        Colors.print(Colors.RED, "🔴 Fatal Error Detected (e.g., Segfault)! Check log for details.")
        # We continue checking for leaks even if a segfault occurred

    # --- Memory Leak Check ---
    memory_leak_found = False # Default to False (optimistic)

    if "All heap blocks were freed -- no leaks are possible" in log_content:
        Colors.print(Colors.GREEN, "🟢 Memory Check OK: Valgrind confirms all heap blocks were freed.")
        memory_leak_found = False
    elif "LEAK SUMMARY:" in log_content:
        print("   Found 'LEAK SUMMARY:', analyzing details...")
        leak_summaries = log_content.split("LEAK SUMMARY:")

        for summary in leak_summaries[1:]:
            if "definitely lost:" in summary and "0 bytes in 0 blocks" not in summary.split("definitely lost:")[1].strip():
                memory_leak_found = True
            if "indirectly lost:" in summary and "0 bytes in 0 blocks" not in summary.split("indirectly lost:")[1].strip():
                memory_leak_found = True
            if "possibly lost:" in summary and "0 bytes in 0 blocks" not in summary.split("possibly lost:")[1].strip():
                memory_leak_found = True
            if "still reachable:" in summary and "0 bytes in 0 blocks" not in summary.split("still reachable:")[1].strip():
                Colors.print(Colors.YELLOW, "   Warning: 'still reachable' leaks detected. (Considered a failure at 42)")
                memory_leak_found = True

        if not memory_leak_found:
            Colors.print(Colors.GREEN, "🟢 Memory Check OK: 'LEAK SUMMARY' found, but all leak categories are 0.")
        else:
            Colors.print(Colors.RED, "🔴 Memory Leak Detected: 'LEAK SUMMARY' reported lost blocks.")
    else:
        Colors.print(Colors.YELLOW, "🟡 Warning: Could not find 'LEAK SUMMARY:' or 'All heap blocks freed' line.")
        Colors.print(Colors.YELLOW, "   This is highly unusual. Valgrind may have failed to run.")
        memory_leak_found = True # Treat as failure

    # --- FD Leak Check (with Regex) ---
    fd_summaries_found = 0
    fd_leak_found = False
    minishell_summary_found = False
    minishell_pid = None

    minishell_basename = os.path.basename(minishell_path)

    # Regex to find PID
    pid_regex = re.compile(r'==(\d+)==.*Command:.*' + re.escape(minishell_basename))

    # Regex to find FD summary
    fd_regex = re.compile(r'==(\d+)==\s+FILE DESCRIPTORS:\s+(\d+)\s+open\s+\((\d+)\s+std\)')

    log_lines = log_content.splitlines()

    # --- Step 1: Find the minishell PID ---
    for line in log_lines:
        match = pid_regex.search(line)
        if match:
            minishell_pid = match.group(1) # Capture group 1 (PID)
            print(f"   Located Minishell PID: {minishell_pid}")
            break

    if minishell_pid is None:
        Colors.print(Colors.YELLOW, f"🟡 Warning: Could not determine PID for '{minishell_path}'. FD check will be less precise.")

    # --- Step 2: Iterate lines applying new rules ---
    for line in log_lines:
        # Rule A: Check for FDs inherited by children
        if "<inherited from parent>" in line:
            fd_leak_found = True
            Colors.print(Colors.RED, f"🔴 FD Leak Detected: Child process inherited FD: {line.strip()}")

        # Rule B: Check 'FILE DESCRIPTORS' summary line
        fd_match = fd_regex.search(line)
        if fd_match:
            fd_summaries_found += 1
            pid = fd_match.group(1)
            open_fds = int(fd_match.group(2))
            std_fds = int(fd_match.group(3))

            print(f"   Analyzing FD summary (PID {pid}): {open_fds} open ({std_fds} std)")

            # Rule C: Strict check for the main minishell process
            if pid == minishell_pid:
                minishell_summary_found = True
                if open_fds != 3 or std_fds != 3:
                    fd_leak_found = True
                    Colors.print(Colors.RED, f"🔴 FD Leak Detected in Minishell (PID {pid}): Expected '3 open (3 std)', but got '{open_fds} open ({std_fds} std)'.")

            # Rule D: Fallback check for *any* other process
            elif open_fds > 3:
                fd_leak_found = True
                Colors.print(Colors.RED, f"🔴 FD Leak Detected in Child (PID {pid}): Found {open_fds} open FDs. (Should be 3)")

    if fd_summaries_found == 0:
        Colors.print(Colors.YELLOW, "🟡 Warning: Could not find 'FILE DESCRIPTORS' summary line.")
        fd_leak_found = True # Failing if summary is missing

    # Rule E: Ensure we *did* check the minishell process
    if minishell_pid and not minishell_summary_found:
         Colors.print(Colors.YELLOW, f"🟡 Warning: Found Minishell PID ({minishell_pid}) but could not find its FD summary line.")
         fd_leak_found = True

    elif not fd_leak_found:
        Colors.print(Colors.GREEN, f"🟢 FD Check OK. Parsed {fd_summaries_found} summaries. No leaks found.")

    # --- Final Verdict ---
    if not memory_leak_found and not fd_leak_found:
        Colors.print(Colors.GREEN + Colors.BOLD, f"\n🎉 Success! No memory or file descriptor leaks detected.")
        return True
    else:
        Colors.print(Colors.RED + Colors.BOLD, f"\n❌ Failure: Leaks or analysis errors detected. Review '{log_file}'.")
        return False


# --- Main execution (No change needed) ---
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Run Minishell leak tests using Valgrind.",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "-m", "--minishell",
        dest="minishell_path",
        default=DEFAULT_MINISHELL_PATH,
        help=f"Path to the minishell executable (default: {DEFAULT_MINISHELL_PATH})"
    )
    parser.add_argument(
        "-l", "--log",
        dest="log_file",
        default=DEFAULT_VALGRIND_LOG,
        help=f"Output path for the Valgrind log file (default: {DEFAULT_VALGRIND_LOG})"
    )
    parser.add_argument(
        "-t", "--timeout",
        dest="timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Timeout for the process in seconds (default: {DEFAULT_TIMEOUT})"
    )
    parser.add_argument(
        "-s", "--suite",
        dest="suite",
        choices=TEST_SUITES.keys(), # (修改) 自动包含 'bonus'
        default="default",
        help=f"Select the test suite to run (choices: {', '.join(TEST_SUITES.keys())}) (default: default)"
    )

    args = parser.parse_args()

    # Check if minishell path exists
    if not os.path.exists(args.minishell_path):
        Colors.print(Colors.RED, f"❌ Error: Minishell executable not found: {args.minishell_path}")
        Colors.print(Colors.RED, "   Please compile with 'make' or specify the path with -m <path>.")
        sys.exit(1)

    # 1. Clean up
    clean_logs(args.log_file)

    # 2. Run tests
    selected_commands = TEST_SUITES.get(args.suite, TEST_SUITES["default"])
    run_success = run_tests(
        args.minishell_path,
        args.log_file,
        args.timeout,
        selected_commands
    )

    if not run_success:
        Colors.print(Colors.YELLOW, "   Test runner failed, attempting to analyze partial log anyway...")

    # 3. Analyze report
    if not analyze_report(args.log_file, args.minishell_path):
        sys.exit(1) # Exit with failure

    sys.exit(0) # Exit with success
