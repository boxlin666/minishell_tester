# tests/test_minishell.py
import pexpect
import pytest
from pathlib import Path
import re
import time

# --- [新修改 1]: 导入 pytest.param ---
# 我们使用 pytest.param 来为每个测试用例添加 "marks"

# --- [新修改 2]: 定义 Mandatory 测试用例 (1-49 节) ---
# 我们将元组 (tuple) 转换为 pytest.param() 对象
# 并添加 id=test_id 来保持 pytest -v 的输出可读性
# 并添加 marks=pytest.mark.mandatory
MANDATORY_CASES = [
    # --- 1. Basic Built-ins and Commands ---
    pytest.param("simple_echo", ["echo hello world"], id="simple_echo", marks=pytest.mark.mandatory),
    pytest.param("echo_with_n_flag", ["echo -n no newline"], id="echo_with_n_flag", marks=pytest.mark.mandatory),
    pytest.param("simple_pwd", ["pwd"], id="simple_pwd", marks=pytest.mark.mandatory),
    pytest.param("cd_and_pwd", ["mkdir test_dir", "cd test_dir", "pwd", "cd ..", "rmdir test_dir"], id="cd_and_pwd", marks=pytest.mark.mandatory),
    pytest.param("cd_to_parent", ["mkdir -p a/b", "cd a/b", "cd ..", "pwd", "cd ..", "/bin/rm -rf a"], id="cd_to_parent", marks=pytest.mark.mandatory),

    # --- 2. Environment Variables (export, unset) ---
    pytest.param("export_and_echo", ["export VAR1=first", "echo $VAR1"], id="export_and_echo", marks=pytest.mark.mandatory),
    pytest.param("export_overwrite", ["export VAR_OW=A", "export VAR_OW=B", "echo $VAR_OW"], id="export_overwrite", marks=pytest.mark.mandatory),
    pytest.param("unset_variable", ["export TEMP_VAR=hello", "unset TEMP_VAR", "echo $TEMP_VAR"], id="unset_variable", marks=pytest.mark.mandatory),
    pytest.param("export_multiple", ["export A=1 B=2 C=hello", "echo $A $B $C"], id="export_multiple", marks=pytest.mark.mandatory),
    pytest.param("unset_multiple", ["export A=1 B=2 C=3", "unset A C", "echo $A$B$C"], id="unset_multiple", marks=pytest.mark.mandatory),
    pytest.param("export_invalid_identifier", ["export 1VAR=fail", "echo $?"], id="export_invalid_identifier", marks=pytest.mark.mandatory),
    pytest.param("export_invalid_identifier_2", ["export VAR=test", "export ?VAR=fail", "echo $VAR"], id="export_invalid_identifier_2", marks=pytest.mark.mandatory),
    pytest.param("export_with_equals_in_value", ["export NEW=4=2", "env | grep NEW=4=2"], id="export_with_equals_in_value", marks=pytest.mark.mandatory),
    pytest.param("export_multi_overwrite", ["export T=e E=c S=h L=o L=ok", "echo $L", "$T$E$S$L", "echo $?"], id="export_multi_overwrite", marks=pytest.mark.mandatory),

    # --- 3. Quotes and Variable Expansion ---
    pytest.param("double_quotes_expansion", ['export D_QUOTE="world"', 'echo "hello $D_QUOTE"'], id="double_quotes_expansion", marks=pytest.mark.mandatory),
    pytest.param("single_quotes_no_expansion", ['export S_QUOTE="world"', 'echo \'hello $S_QUOTE\''], id="single_quotes_no_expansion", marks=pytest.mark.mandatory),
    pytest.param("undefined_var", ["echo $THIS_VAR_IS_NOT_SET"], id="undefined_var", marks=pytest.mark.mandatory),
    pytest.param("exit_status_success", ["/bin/true", "echo $?"], id="exit_status_success", marks=pytest.mark.mandatory),
    pytest.param("exit_status_failure", ["/bin/false", "echo $?"], id="exit_status_failure", marks=pytest.mark.mandatory),
    pytest.param("echo_space_var", ['echo "   $   "'], id="echo_space_var", marks=pytest.mark.mandatory),
    pytest.param("echo_vars", ['echo "$USER$HOME"'], id="echo_vars", marks=pytest.mark.mandatory),
    pytest.param("echo_vars_with_dollar", ['echo "$USER$HOME$"'], id="echo_vars_with_dollar", marks=pytest.mark.mandatory),
    pytest.param("expansion_empty_var", ["export EMPTY_VAR=", 'echo "hello$EMPTY_VARworld"'], id="expansion_empty_var", marks=pytest.mark.mandatory),
    pytest.param("expansion_in_single_quotes_inside_double", ['echo "This is \'$USER\'"'], id="expansion_in_single_quotes_inside_double", marks=pytest.mark.mandatory),
    pytest.param("echo_empty_double_quotes", ['echo ""'], id="echo_empty_double_quotes", marks=pytest.mark.mandatory),
    pytest.param("export_concat_vars_and_run", ["export T=e E=c S=h L=o", "$T$E$S$L -nn"], id="export_concat_vars_and_run", marks=pytest.mark.mandatory),
    pytest.param("expansion_mixed_quotes_cmd", ["export T=e E=c S=h L=o", '$T$E"C"$L "" -""n', "echo $?"], id="expansion_mixed_quotes_cmd", marks=pytest.mark.mandatory),

    # --- 4. Pipes ---
    pytest.param("simple_pipe", ["echo 'abc' | grep b"], id="simple_pipe", marks=pytest.mark.mandatory),
    pytest.param("multiple_pipes", ["echo 'a test b test c other' | grep test | wc -l"], id="multiple_pipes", marks=pytest.mark.mandatory),
    pytest.param("pipe_exit_status_true", ["/bin/false | /bin/true", "echo $?"], id="pipe_exit_status_true", marks=pytest.mark.mandatory),
    pytest.param("pipe_exit_status_false", ["/bin/true | /bin/false", "echo $?"], id="pipe_exit_status_false", marks=pytest.mark.mandatory),

    # --- 5. Redirections (添加了清理) ---
    pytest.param("redirect_stdout", ["echo 'content' > outfile.txt", "cat outfile.txt", "/bin/rm outfile.txt"], id="redirect_stdout", marks=pytest.mark.mandatory),
    pytest.param("redirect_stdout_append", ["echo 'line1' > append.txt", "echo 'line2' >> append.txt", "cat append.txt", "/bin/rm append.txt"], id="redirect_stdout_append", marks=pytest.mark.mandatory),
    pytest.param("redirect_stdin", ["echo 'input for wc' > infile.txt", "wc -w < infile.txt", "/bin/rm infile.txt"], id="redirect_stdin", marks=pytest.mark.mandatory),
    pytest.param("heredoc_simple", ["cat << EOF\nhello from heredoc\nEOF"], id="heredoc_simple", marks=pytest.mark.mandatory),
    pytest.param("heredoc_with_pipe", ["cat << EOF | wc -c\nline1\nline22\nEOF"], id="heredoc_with_pipe", marks=pytest.mark.mandatory),
    pytest.param("heredoc_no_expansion", ["export A=world", "cat << 'EOF'\nhello $A\nEOF"], id="heredoc_no_expansion", marks=pytest.mark.mandatory),
    pytest.param("redir_builtin", ["pwd > pwd_out.txt", "cat pwd_out.txt", "/bin/rm pwd_out.txt"], id="redir_builtin", marks=pytest.mark.mandatory),
    pytest.param("pipe_and_redir_out", ["echo 'abc' | grep b > b_out.txt", "cat b_out.txt", "/bin/rm b_out.txt"], id="pipe_and_redir_out", marks=pytest.mark.mandatory),
    pytest.param("multiple_redirs", ["echo 'in' > in.txt", "cat < in.txt > out.txt", "cat out.txt", "/bin/rm in.txt out.txt"], id="multiple_redirs", marks=pytest.mark.mandatory),
    pytest.param("create_empty_file", ["> empty_file.txt", "ls -l empty_file.txt", "/bin/rm empty_file.txt"], id="create_empty_file", marks=pytest.mark.mandatory),
    pytest.param("redir_on_pipe_lhs", ["/bin/echo hi > outfile01 | /bin/echo bye", "cat outfile01", "/bin/rm -f outfile01"], id="redir_on_pipe_lhs", marks=pytest.mark.mandatory),
    pytest.param("redir_to_quoted_filename", ["echo content >'>'", "cat '>'", "/bin/rm -f '>'"], id="redir_to_quoted_filename", marks=pytest.mark.mandatory),
    pytest.param("append_to_literal_var_filename", ["echo line1 >> '$USER'", "echo line2 >> '$USER'", "cat '$USER'", "/bin/rm -f '$USER'"], id="append_to_literal_var_filename", marks=pytest.mark.mandatory),

    # --- 6. Error Handling & Edge Cases (添加了清理) ---
    pytest.param("command_not_found", ["a_command_that_does_not_exist", "echo $?"], id="command_not_found", marks=pytest.mark.mandatory),
    pytest.param("cd_non_existent_dir", ["cd /non/existent/path/", "echo $?"], id="cd_non_existent_dir", marks=pytest.mark.mandatory),
    pytest.param("empty_command", ["", "echo 'after empty line'"], id="empty_command", marks=pytest.mark.mandatory),
    pytest.param("command_with_only_spaces", ["   ", "echo 'after spaces'"], id="command_with_only_spaces", marks=pytest.mark.mandatory),
    pytest.param("redirect_no_permission", ["touch perm.txt", "chmod 000 perm.txt", "echo hello > perm.txt", "echo $?", "chmod 644 perm.txt", "/bin/rm perm.txt"], id="redirect_no_permission", marks=pytest.mark.mandatory),
    pytest.param("cat_non_existent", ["cat non_existent_file.txt", "echo $?"], id="cat_non_existent", marks=pytest.mark.mandatory),
    pytest.param("ls_no_permission", ["mkdir test_dir_perm", "chmod 000 test_dir_perm", "ls test_dir_perm", "echo $?", "chmod 755 test_dir_perm", "rmdir test_dir_perm"], id="ls_no_permission", marks=pytest.mark.mandatory),
    pytest.param("exec_is_a_directory", ["mkdir test_dir_isadir", "./test_dir_isadir", "echo $?", "rmdir test_dir_isadir"], id="exec_is_a_directory", marks=pytest.mark.mandatory),
    pytest.param("cmd_is_dot_dot", ["..", "echo $?"], id="cmd_is_dot_dot", marks=pytest.mark.mandatory),
    pytest.param("cmd_is_dot_dot_slash", ["../", "echo $?"], id="cmd_is_dot_dot_slash", marks=pytest.mark.mandatory),
    pytest.param("redir_token_as_command", [">> asd", "echo $?"], id="redir_token_as_command", marks=pytest.mark.mandatory),
    pytest.param("exec_no_permission", ["touch no_exec_file", "chmod 000 no_exec_file", "./no_exec_file", "echo $?", "chmod 644 no_exec_file", "/bin/rm no_exec_file"], id="exec_no_permission", marks=pytest.mark.mandatory),

    # --- 7. Syntax Errors (Parser Tests) ---
    pytest.param("syntax_lone_redir_out", [">", "echo $?"], id="syntax_lone_redir_out", marks=pytest.mark.mandatory),
    pytest.param("syntax_lone_redir_in", ["<", "echo $?"], id="syntax_lone_redir_in", marks=pytest.mark.mandatory),
    pytest.param("syntax_redir_in_out_mix", ["> <", "echo $?"], id="syntax_redir_in_out_mix", marks=pytest.mark.mandatory),
    pytest.param("syntax_pipe_start", ["| ls", "echo $?"], id="syntax_pipe_start", marks=pytest.mark.mandatory),
    pytest.param("syntax_double_pipe", ["ls | | grep a", "echo $?"], id="syntax_double_pipe", marks=pytest.mark.mandatory),
    pytest.param("syntax_redir_no_file", ["echo hello >", "echo $?"], id="syntax_redir_no_file", marks=pytest.mark.mandatory),
    pytest.param("syntax_double_redir_in", ["< in.txt < in2.txt cat", "echo $?"], id="syntax_double_redir_in", marks=pytest.mark.mandatory),
    pytest.param("syntax_pipe_redir_mix", ["echo hello | > outfile", "echo $?", "/bin/rm -f outfile"], id="syntax_pipe_redir_mix", marks=pytest.mark.mandatory),
    pytest.param("syntax_heredoc_pipe", ["<<| echo wtf", "echo $?"], id="syntax_heredoc_pipe", marks=pytest.mark.mandatory),
    pytest.param("syntax_append_pipe", [">>| echo wtf", "echo $?"], id="syntax_append_pipe", marks=pytest.mark.mandatory),
    pytest.param("syntax_multiple_empty_pipes", ["| | | | test", "echo $?"], id="syntax_multiple_empty_pipes", marks=pytest.mark.mandatory),

    # --- 8. (新增) 逻辑运算符和子 Shell (我们调试的核心) ---
    # (注意: 42 Cursus 中, 逻辑运算符 && || 和 () 属于 bonus.
    #  但你把它们列在了 1-49 节, 我暂时将它们归为 mandatory.
    #  如果你想把它们归为 bonus, 仅需修改下面的 'marks=')
    # 8.1 顶层逻辑运算符
    pytest.param("logical_and_fail", ["true && false", "echo $?"], id="logical_and_fail", marks=pytest.mark.mandatory),
    pytest.param("logical_and_short_circuit", ["false && true", "echo $?"], id="logical_and_short_circuit", marks=pytest.mark.mandatory),
    pytest.param("logical_or_success", ["false || true", "echo $?"], id="logical_or_success", marks=pytest.mark.mandatory),
    pytest.param("logical_or_short_circuit", ["true || false", "echo $?"], id="logical_or_short_circuit", marks=pytest.mark.mandatory),
    # 8.2 子 Shell ( ... ) 退出码
    pytest.param("subshell_simple_fail", ["(false)", "echo $?"], id="subshell_simple_fail", marks=pytest.mark.mandatory),
    pytest.param("subshell_simple_success", ["(true)", "echo $?"], id="subshell_simple_success", marks=pytest.mark.mandatory),
    pytest.param("subshell_logical_and_fail", ["(true && false)", "echo $?"], id="subshell_logical_and_fail", marks=pytest.mark.mandatory),
    pytest.param("subshell_logical_and_sc", ["(false && true)", "echo $?"], id="subshell_logical_and_sc", marks=pytest.mark.mandatory),
    pytest.param("subshell_logical_or_success", ["(false || true)", "echo $?"], id="subshell_logical_or_success", marks=pytest.mark.mandatory),
    pytest.param("subshell_no_fork_command", ["(cd .)", "echo $?"], id="subshell_no_fork_command", marks=pytest.mark.mandatory),
    pytest.param("subshell_nested_fail", ["((true && (false || true)) && false)", "echo $?"], id="subshell_nested_fail", marks=pytest.mark.mandatory),
    pytest.param("subshell_nested_success", ["((false && true) || true)", "echo $?"], id="subshell_nested_success", marks=pytest.mark.mandatory),
    # 8.3 管道和子 Shell 组合
    pytest.param("pipe_subshell_rhs_fail", ["true | (true && false)", "echo $?"], id="pipe_subshell_rhs_fail", marks=pytest.mark.mandatory),
    pytest.param("pipe_subshell_rhs_success", ["false | (false || true)", "echo $?"], id="pipe_subshell_rhs_success", marks=pytest.mark.mandatory),
    pytest.param("pipe_subshell_lhs_fail", ["(true && false) | true", "echo $?"], id="pipe_subshell_lhs_fail", marks=pytest.mark.mandatory),
    pytest.param("pipe_subshell_lhs_fail_2", ["(true && false) | false", "echo $?"], id="pipe_subshell_lhs_fail_2", marks=pytest.mark.mandatory),
    # 8.4 完整复现我们修复的 bug
    pytest.param("original_bug_repro_simple", ["echo 1 | (grep 1 && grep 2)", "echo $?"], id="original_bug_repro_simple", marks=pytest.mark.mandatory),
    pytest.param("original_bug_repro_full", ["(echo 1 && echo 2) | (grep 1 && grep 2)", "echo $?"], id="original_bug_repro_full", marks=pytest.mark.mandatory),
    pytest.param("original_bug_variation_or", ["(echo 1 && echo 2) | (grep 1 || grep 2)", "echo $?"], id="original_bug_variation_or", marks=pytest.mark.mandatory),
    pytest.param("original_bug_variation_fail_sc", ["(echo 1 && echo 2) | (grep 3 && grep 1)", "echo $?"], id="original_bug_variation_fail_sc", marks=pytest.mark.mandatory),
    # 8.5 子 Shell 环境隔离
    pytest.param("subshell_redir_and_pipe", ["(echo subshell_output > subshell_file.txt) | wc -c", "cat subshell_file.txt", "/bin/rm subshell_file.txt"], id="subshell_redir_and_pipe", marks=pytest.mark.mandatory),

    # --- 9. (新增) 高级变量展开与 "引号地狱" (Parser/Expander Tests) ---
    pytest.param("expansion_exit_status_concat", ["/bin/true", '''echo $?"-is-zero"'''], id="expansion_exit_status_concat", marks=pytest.mark.mandatory),
    pytest.param("expansion_exit_status_mixed", ["/bin/false", '''echo "Exit code: $? User: $USER"'''], id="expansion_exit_status_mixed", marks=pytest.mark.mandatory),
    pytest.param("expansion_literal_dollar_1", ["""echo '$='"""], id="expansion_literal_dollar_1", marks=pytest.mark.mandatory),
    pytest.param("expansion_literal_dollar_2", ['''echo "$ "'''], id="expansion_literal_dollar_2", marks=pytest.mark.mandatory),
    pytest.param("expansion_literal_dollar_trailing", ["echo $USER$"], id="expansion_literal_dollar_trailing", marks=pytest.mark.mandatory),
    pytest.param("expansion_bash_i18n_syntax", ['''echo $"HOME"$USER'''], id="expansion_bash_i18n_syntax", marks=pytest.mark.mandatory),
    pytest.param("expansion_concat_unset_vars", ["echo $USER$TESTNOTFOUND$HOME$"], id="expansion_concat_unset_vars", marks=pytest.mark.mandatory),
    pytest.param("expansion_quote_hell_1", ['''echo "'$USER'"'''], id="expansion_quote_hell_1", marks=pytest.mark.mandatory),
    pytest.param("expansion_quote_hell_2", ["""echo '"$USER"'"""], id="expansion_quote_hell_2", marks=pytest.mark.mandatory),
    pytest.param("expansion_quote_hell_3", ['''echo "'"$USER"'"'''], id="expansion_quote_hell_3", marks=pytest.mark.mandatory),
    pytest.param("expansion_quote_hell_4", ["""echo '"'$USER'"'"""], id="expansion_quote_hell_4", marks=pytest.mark.mandatory),
    pytest.param("expansion_quote_hell_5", ['''echo ""'""""""$USER""""""'""'''], id="expansion_quote_hell_5", marks=pytest.mark.mandatory),
    pytest.param("expansion_quote_hell_6", ["""echo """""""'"$USER"'""""""" """], id="expansion_quote_hell_6", marks=pytest.mark.mandatory),
    pytest.param("expansion_quote_field_splitting", ["""echo $USER'$USER'text $USER $USER''"""], id="expansion_quote_field_splitting", marks=pytest.mark.mandatory),

    # --- 10. (新增) Built-in: echo -n 标志处理 ---
    pytest.param("builtin_echo_n_simple", ["echo -n hello", "echo world"], id="builtin_echo_n_simple", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_n_multiple_flags", ["echo -n -n -nnnn -n hello"], id="builtin_echo_n_multiple_flags", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_n_flag_as_text_1", ['''echo -n"-n" hello'''], id="builtin_echo_n_flag_as_text_1", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_n_flag_as_text_2", ['''echo "-n" hello'''], id="builtin_echo_n_flag_as_text_2", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_n_flag_as_text_3", ["echo test -n"], id="builtin_echo_n_flag_as_text_3", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_empty_1", ["echo", "echo next line"], id="builtin_echo_empty_1", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_empty_2", ['''echo ""''', "echo next line"], id="builtin_echo_empty_2", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_empty_3", ["""echo ''""", "echo next line"], id="builtin_echo_empty_3", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_empty_4", ['''echo "" ''''', "echo next line"], id="builtin_echo_empty_4", marks=pytest.mark.mandatory),

    # --- 11. (新增) 复杂的重定向与管道 ---
    # ("redir_pipe_lhs_fail", ["/bin/echo <no_such_file_123 <no_such_file_456 hi | /bin/echo 42", "echo $?"]), # (已注释掉)

    # --- 12. (新增) 命令解析 (大小写, 引号, 空格) ---
    pytest.param("cmd_builtin_case_sensitivity", ["PWD"], id="cmd_builtin_case_sensitivity", marks=pytest.mark.mandatory),
    pytest.param("cmd_path_case_sensitivity", ["LS"], id="cmd_path_case_sensitivity", marks=pytest.mark.mandatory),
    pytest.param("cmd_leading_whitespace", ["           /bin/echo hello"], id="cmd_leading_whitespace", marks=pytest.mark.mandatory),
    pytest.param("cmd_quoted_leading_space", ['''" PWD"'''], id="cmd_quoted_leading_space", marks=pytest.mark.mandatory),
    pytest.param("cmd_complex_quote_removal", ["""p""''''w''''''""""""''''''''''''''''''''''''''''''''d"""], id="cmd_complex_quote_removal", marks=pytest.mark.mandatory),
    pytest.param("cmd_from_var_concat_1", ['export T="s"', "l$T -a"], id="cmd_from_var_concat_1", marks=pytest.mark.mandatory),
    pytest.param("cmd_from_var_concat_2", ['export T=ech', '''$T"o" -n "hello"'''], id="cmd_from_var_concat_2", marks=pytest.mark.mandatory),
    pytest.param("cmd_empty_var", ["$NOVAR"], id="cmd_empty_var", marks=pytest.mark.mandatory),

    # --- 13. (新增) 重定向与 Heredoc 的高级展开 ---
    pytest.param("redir_quoted_filename_complex", ['''>">" asd''', "/bin/rm -f '>'"], id="redir_quoted_filename_complex", marks=pytest.mark.mandatory),
    pytest.param("redir_filename_expand_1", ['export VAR=temp_file', 'echo content > $VAR', 'cat $VAR', '/bin/rm -f $VAR'], id="redir_filename_expand_1", marks=pytest.mark.mandatory),
    pytest.param("redir_filename_expand_2", ["echo content > '$USER'", "cat '$USER'", "/bin/rm -f '$USER'"], id="redir_filename_expand_2", marks=pytest.mark.mandatory),
    pytest.param("redir_filename_expand_3", ['''echo content > "$H"OM"E"''', "cat $HOME", "/bin/rm -f $HOME"], id="redir_filename_expand_3", marks=pytest.mark.mandatory),
    pytest.param("heredoc_delimiter_no_expansion", ["export A=Expanded", '''cat << "$USER"\n$A\n$USER'''], id="heredoc_delimiter_no_expansion", marks=pytest.mark.mandatory),
    pytest.param("heredoc_delimiter_quoted_expansion", ["export A=Expanded", '''cat << "$US"E"R"\n$A\n$USER'''], id="heredoc_delimiter_quoted_expansion", marks=pytest.mark.mandatory),

    # --- 14. (新增) `echo -n` 标志的复杂解析 ---
    pytest.param("builtin_echo_n_case_sensitivity", ['''"echo" "-n"'''], id="builtin_echo_n_case_sensitivity", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_n_with_empty_args", ['''echo "" "" "" -n -n -n -n hello'''], id="builtin_echo_n_with_empty_args", marks=pytest.mark.mandatory),

    # --- 15. (新增) 变量中的特殊字符与 `exit` ---
    pytest.param("special_char_in_var_pipe", ['export T="|"', "echo pipe $T grep pipe"], id="special_char_in_var_pipe", marks=pytest.mark.mandatory),
    pytest.param("special_char_in_var_redir", ['export T=">"', "echo redir $T file"], id="special_char_in_var_redir", marks=pytest.mark.mandatory),
    pytest.param("syntax_adv_pipe_redir_1", ["<| echo ok"], id="syntax_adv_pipe_redir_1", marks=pytest.mark.mandatory),
    pytest.param("syntax_adv_pipe_redir_2", [">| echo sure"], id="syntax_adv_pipe_redir_2", marks=pytest.mark.mandatory),

    # --- 16. (新增) Globbing 和 Tilde 展开 ---
    # (注意: Globbing 和 Tilde 也是 bonus. 同样, 你可以修改 'marks=')
    pytest.param("globbing_echo_no_match", ["echo $USER =inter hello*hello"], id="globbing_echo_no_match", marks=pytest.mark.mandatory),
    pytest.param("globbing_cd_no_match", ["cd ?"], id="globbing_cd_no_match", marks=pytest.mark.mandatory),
    pytest.param("tilde_expansion_user", ["echo ~42"], id="tilde_expansion_user", marks=pytest.mark.mandatory),

    # --- 17. (新增) Built-in: cd (高级) ---
    pytest.param("builtin_cd_no_args", ["pwd", "cd", "pwd"], id="builtin_cd_no_args", marks=pytest.mark.mandatory),
    pytest.param("builtin_cd_minus", ["mkdir -p test_dir/inner", "cd test_dir/inner", "pwd", "cd ../", "pwd", "cd -", "pwd", "cd ../..", "/bin/rm -rf test_dir"], id="builtin_cd_minus", marks=pytest.mark.mandatory),
    pytest.param("builtin_cd_path_norm_1", ["pwd", "cd //////", "pwd"], id="builtin_cd_path_norm_1", marks=pytest.mark.mandatory),
    pytest.param("builtin_cd_path_norm_2", ["pwd", "cd ./././", "pwd"], id="builtin_cd_path_norm_2", marks=pytest.mark.mandatory),
    pytest.param("builtin_cd_too_many_args", ["cd /bin /etc"], id="builtin_cd_too_many_args", marks=pytest.mark.mandatory),
    pytest.param("builtin_cd_not_a_dir", ["touch tmp_file", "cd tmp_file", "/bin/rm tmp_file"], id="builtin_cd_not_a_dir", marks=pytest.mark.mandatory),

    # --- 18. (新增) Built-in: env, pwd (带参数) ---
    pytest.param("builtin_env_with_args", ["env what"], id="builtin_env_with_args", marks=pytest.mark.mandatory),
    pytest.param("builtin_pwd_with_args", ["pwd test42"], id="builtin_pwd_with_args", marks=pytest.mark.mandatory),

    # --- 19. (新增) Built-in: export (高级) ---
    pytest.param("builtin_export_invalid_id_1", ["export =42"], id="builtin_export_invalid_id_1", marks=pytest.mark.mandatory),
    pytest.param("builtin_export_invalid_id_2", ["export 1TEST=hello"], id="builtin_export_invalid_id_2", marks=pytest.mark.mandatory),
    pytest.param("builtin_export_invalid_id_3", ["export TE-ST=100"], id="builtin_export_invalid_id_3", marks=pytest.mark.mandatory),
    pytest.param("builtin_export_invalid_id_4", ["export ?=hallo"], id="builtin_export_invalid_id_4", marks=pytest.mark.mandatory),
    pytest.param("builtin_export_valid_id_1", ["export _TEST=123", "echo $_TEST"], id="builtin_export_valid_id_1", marks=pytest.mark.mandatory),
    pytest.param("builtin_export_in_pipe_scope", ["export EXP_PIPE=aaa", "export EXP_PIPE=bbb | echo pipe", "echo $EXP_PIPE"], id="builtin_export_in_pipe_scope", marks=pytest.mark.mandatory),

    # --- 20. (新增) Built-in: unset (高级) ---
    pytest.param("builtin_unset_no_args", ["unset"], id="builtin_unset_no_args", marks=pytest.mark.mandatory),
    pytest.param("builtin_unset_invalid_id_1", ["unset ?"], id="builtin_unset_invalid_id_1", marks=pytest.mark.mandatory),
    pytest.param("builtin_unset_invalid_id_2", ['''unset ""'''], id="builtin_unset_invalid_id_2", marks=pytest.mark.mandatory),
    pytest.param("builtin_unset_expanded_var", ["unset $HOME"], id="builtin_unset_expanded_var", marks=pytest.mark.mandatory),
    pytest.param("builtin_unset_builtin_name", ["unset unset"], id="builtin_unset_builtin_name", marks=pytest.mark.mandatory),

    # --- 21. (新增) Built-in: exit (高级) ---
    pytest.param("builtin_exit_too_many_args", ["exit 1 2"], id="builtin_exit_too_many_args", marks=pytest.mark.mandatory),

    # --- 22. (新增) `echo` 和 i18n (高级) ---
    pytest.param("expansion_exit_status_concat_2", ['''echo $?"42"'''], id="expansion_exit_status_concat_2", marks=pytest.mark.mandatory),
    pytest.param("expansion_i18n_syntax_2", ['''echo $"HOM"E$USER'''], id="expansion_i18n_syntax_2", marks=pytest.mark.mandatory),
    pytest.param("expansion_i18n_syntax_3", ['''echo $"42$"'''], id="expansion_i18n_syntax_3", marks=pytest.mark.mandatory),
    pytest.param("expansion_literal_pipe", ['''echo "cat lol.c | cat > lol.c"'''], id="expansion_literal_pipe", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_dash_variants", ["echo -", "echo --"], id="builtin_echo_dash_variants", marks=pytest.mark.mandatory),
    pytest.param("builtin_echo_case_sensitivity_2", ["eCho hello"], id="builtin_echo_case_sensitivity_2", marks=pytest.mark.mandatory),

    # --- 23. (新增) 多个重定向的优先级 ---
    pytest.param("redir_multiple_out", ["ls > ./outfiles/outfileA > ./outfiles/outfileB", "cat ./outfiles/outfileA", "cat ./outfiles/outfileB", "/bin/rm -f ./outfiles/outfileA ./outfiles/outfileB"], id="redir_multiple_out", marks=pytest.mark.mandatory),
    pytest.param("redir_multiple_in", ["echo 'fileA' > ./outfiles/inA.txt", "echo 'fileB' > ./outfiles/inB.txt", "cat < ./outfiles/inA.txt < ./outfiles/inB.txt", "/bin/rm -f ./outfiles/inA.txt ./outfiles/inB.txt"], id="redir_multiple_in", marks=pytest.mark.mandatory),
    pytest.param("redir_multiple_mixed_out", ["echo 'hello' > ./outfiles/outA", "echo 'world' > ./outfiles/outB", "ls > ./outfiles/outA >> ./outfiles/outB", "cat ./outfiles/outA", "cat ./outfiles/outB", "/bin/rm -f ./outfiles/outA ./outfiles/outB"], id="redir_multiple_mixed_out", marks=pytest.mark.mandatory),
    pytest.param("redir_in_with_filename_arg", ["echo 'stdin' > ./outfiles/in.txt", "echo 'arg' > ./outfiles/arg.txt", "cat < ./outfiles/in.txt ./outfiles/arg.txt", "/bin/rm -f ./outfiles/in.txt ./outfiles/arg.txt"], id="redir_in_with_filename_arg", marks=pytest.mark.mandatory),

    # --- 24. (新增) 重定向错误处理 (关键测试) ---
    pytest.param("redir_out_perm_fail", ["touch ./outfiles/perm_denied", "chmod 000 ./outfiles/perm_denied", "ls > ./outfiles/outfileA > ./outfiles/perm_denied", "ls ./outfiles/outfileA", "chmod 644 ./outfiles/perm_denied", "/bin/rm -f ./outfiles/outfileA ./outfiles/perm_denied"], id="redir_out_perm_fail", marks=pytest.mark.mandatory),
    pytest.param("redir_in_fail_out_ok", ["cat < missing_file > ./outfiles/outfileA", "ls ./outfiles/outfileA", "/bin/rm -f ./outfiles/outfileA"], id="redir_in_fail_out_ok", marks=pytest.mark.mandatory),
    pytest.param("redir_pipe_lhs_fail_rhs_ok", ["mkdir -p ./outfiles", "echo 'hello' > ./outfiles/in.txt", "cat < missing_file | cat < ./outfiles/in.txt", "/bin/rm -f ./outfiles/in.txt"], id="redir_pipe_lhs_fail_rhs_ok", marks=pytest.mark.mandatory),
    pytest.param("redir_as_command_in", ["< missing_file"], id="redir_as_command_in", marks=pytest.mark.mandatory),

    # --- 25. (新增) 管道和重定向的复杂交互 ---
    pytest.param("redir_pipe_lhs_out_stealing", ["mkdir -p ./outfiles","echo hi > ./outfiles/outfileA | echo bye", "cat ./outfiles/outfileA", "/bin/rm -f ./outfiles/outfileA"], id="redir_pipe_lhs_out_stealing", marks=pytest.mark.mandatory),
    pytest.param("redir_pipe_stdin_precedence", ["mkdir -p ./outfiles", "echo 'pipe_in' > ./outfiles/inA.txt", "echo 'file_in' > ./outfiles/inB.txt", "cat < ./outfiles/inA.txt | cat < ./outfiles/inB.txt", "/bin/rm -f ./outfiles/inA.txt ./outfiles/inB.txt"], id="redir_pipe_stdin_precedence", marks=pytest.mark.mandatory),
    pytest.param("redir_pipe_lhs_in", ["echo 'hello' > ./outfiles/in.txt", "echo hi < ./outfiles/in.txt | cat", "/bin/rm -f ./outfiles/in.txt"], id="redir_pipe_lhs_in", marks=pytest.mark.mandatory),

    # --- 26. (新增) Heredocs (分隔符展开) ---
    pytest.param("heredoc_no_expand_single_quotes", ["export A=world", "cat << 'EOF'\nhello $A\nEOF"], id="heredoc_no_expand_single_quotes", marks=pytest.mark.mandatory),
    pytest.param("heredoc_no_expand_double_quotes", ["export A=world", "cat << \"EOF\"\nhello $A\nEOF"], id="heredoc_no_expand_double_quotes", marks=pytest.mark.mandatory),
    pytest.param("heredoc_before_command", ["<< EOF cat\nhello world\nEOF"], id="heredoc_before_command", marks=pytest.mark.mandatory),

    # --- 27. (新增) 文件名展开 (引号和空格) ---
    pytest.param("redir_filename_with_spaces", ["echo 'spaces' > \"./outfiles/file name with spaces\"", "cat < \"./outfiles/file name with spaces\"", "/bin/rm -f \"./outfiles/file name with spaces\""], id="redir_filename_with_spaces", marks=pytest.mark.mandatory),
    pytest.param("redir_filename_quote_concat", ["echo 'concat' > \"./outfiles/1\"\"2\"\"3\"", "cat < \"./outfiles/123\"", "/bin/rm -f \"./outfiles/123\""], id="redir_filename_quote_concat", marks=pytest.mark.mandatory),
    pytest.param("redir_with_extra_args", ["/bin/echo 42 > ./outfiles/outfileA 42", "cat ./outfiles/outfileA", "/bin/rm -f ./outfiles/outfileA"], id="redir_with_extra_args", marks=pytest.mark.mandatory),

    # --- 28. (新增) $? 退出状态码的传递与重置 ---
    pytest.param("exit_status_reset_by_builtin", ["a_non_existent_command", "unset USER"], id="exit_status_reset_by_builtin", marks=pytest.mark.mandatory),
    pytest.param("exit_status_double_expansion", ["a_non_existent_command", "expr $? + $?"], id="exit_status_double_expansion", marks=pytest.mark.mandatory),
    pytest.param("exit_status_reset_by_builtin_2", ["a_non_existent_command", "pwd"], id="exit_status_reset_by_builtin_2", marks=pytest.mark.mandatory),

    # --- 29. (新增) 解析器: 空参数与带引号的命令 ---
    pytest.param("parser_empty_string_arg", ['''touch ""''', '''/bin/ls -ld ""''', '''/bin/rm -f ""'''], id="parser_empty_string_arg", marks=pytest.mark.mandatory),
    pytest.param("parser_whitespace_string_arg", ['''touch "  "''', '''/bin/ls -ld "  "''', '''/bin/rm -f "  "'''], id="parser_whitespace_string_arg", marks=pytest.mark.mandatory),
    pytest.param("cmd_quoted_full_path", ['''"/bin/echo" hello from quoted path'''], id="cmd_quoted_full_path", marks=pytest.mark.mandatory),
    pytest.param("cmd_single_quoted_cmd_with_arg", ['''/bin/echo test1'''], id="cmd_single_quoted_cmd_with_arg", marks=pytest.mark.mandatory),
    pytest.param("parser_word_joining_cmd", ['''"./""ls"'''], id="parser_word_joining_cmd", marks=pytest.mark.mandatory),

    # --- 30. (新增) 执行器: 特殊文件与目录 ---
    pytest.param("exec_is_a_directory", ["/bin/"], id="exec_is_a_directory", marks=pytest.mark.mandatory),
    pytest.param("exec_relative_not_found", ["./a_non_existent_script.sh"], id="exec_relative_not_found", marks=pytest.mark.mandatory),

    # --- 31. (新增) 重定向: 读/写竞争条件 ---
    pytest.param("redir_in_place_overwrite", ["echo 'content' > ./whatever", "cat <./whatever >./whatever", "cat ./whatever", "/bin/rm ./whatever"], id="redir_in_place_overwrite", marks=pytest.mark.mandatory),

    # --- 32. (新增) 压力测试: 管道与 Awk ---
    pytest.param("stress_test_pipe_awk_mult_table", ["awk 'BEGIN{for(i=1;i<=10;i++){for(j=1;j<=10;j++){printf(\"%4d \",i*j)} printf(\"\\n\")}}' /dev/null"], id="stress_test_pipe_awk_mult_table", marks=pytest.mark.mandatory),

    # --- 33. (新增) 高级 export 和 unset ---
    pytest.param("builtin_export_overwrite_samelin", ["export T=a T=b T=c", "echo $T"], id="builtin_export_overwrite_samelin", marks=pytest.mark.mandatory),
    pytest.param("builtin_unset_multiple", ["export a=1 b=2 c=3", "unset a c", "echo $a $b $c"], id="builtin_unset_multiple", marks=pytest.mark.mandatory),
    pytest.param("builtin_unset_mixed", ["export a=1 b=2 c=3", "unset a q w c e r", "echo $a $b $c"], id="builtin_unset_mixed", marks=pytest.mark.mandatory),

    # --- 34. (新增) 解析器: "粘连" 的 cd 命令 ---
    pytest.param("parser_cd_no_space_cmd", ["cd.."], id="parser_cd_no_space_cmd", marks=pytest.mark.mandatory),

    # --- 35. (新增) PWD 环境变量更新 (带空格的路径) ---
    pytest.param("builtin_pwd_update_with_spaces", [
        "mkdir \"tmp_test folder\"",
        "cd \"tmp_test folder\"",
        "pwd",
        "cd ..",
        "rm -rf \"tmp_test folder\""
    ], id="builtin_pwd_update_with_spaces", marks=pytest.mark.mandatory),

    # --- 36. (新增) ANSI-C Quoting ($'...') 和 i18n ($"...") ---
    pytest.param("expansion_ansi_c_quoting", ["echo $'HOME'"], id="expansion_ansi_c_quoting", marks=pytest.mark.mandatory),
    pytest.param("expansion_ansi_c_quoting_concat", ["echo $'HOM'E$USER"], id="expansion_ansi_c_quoting_concat", marks=pytest.mark.mandatory),
    pytest.param("expansion_i18n_ansi_c_nested", ["echo $\"'HOM'E\"$USER"], id="expansion_i18n_ansi_c_nested", marks=pytest.mark.mandatory),

    # --- 37. (新增) 变量中的命令 (Word Splitting) ---
    pytest.param("exec_cmd_from_var_simple", ["export CMD=\"/bin/echo\"", "$CMD hello"], id="exec_cmd_from_var_simple", marks=pytest.mark.mandatory),
    pytest.param("exec_cmd_from_var_no_splitting", ["export CMD_WITH_ARG=\"/bin/echo 42\"", "\"$CMD_WITH_ARG\""], id="exec_cmd_from_var_no_splitting", marks=pytest.mark.mandatory),
    pytest.param("exec_cmd_from_var_quoted_name", ["export CMD_WITH_ARG=\"/bin/echo 42\"", "\"CMD_WITH_ARG\""], id="exec_cmd_from_var_quoted_name", marks=pytest.mark.mandatory),

    # --- 38. (新增) PATH 与 execve 核心功能 (高价值) ---
    pytest.param("exec_builtin_without_path", ["export OLD_PATH=$PATH", "unset PATH", "pwd", "export PATH=$OLD_PATH"], id="exec_builtin_without_path", marks=pytest.mark.mandatory),
    pytest.param("exec_external_without_path", ["export OLD_PATH=$PATH", "unset PATH", "ls"], id="exec_external_without_path", marks=pytest.mark.mandatory),

    # --- 39. (新增) 解析器: 引号与特殊字符 ---
    pytest.param("parser_partial_quoted_cmd", ["""'e'cho 42"""], id="parser_partial_quoted_cmd", marks=pytest.mark.mandatory),
    pytest.param("parser_quoted_pipe_operator", ["""echo 1 '|' echo 2"""], id="parser_quoted_pipe_operator", marks=pytest.mark.mandatory),
    pytest.param("parser_quoted_redir_operator", ["""echo 1 '>' echo 2"""], id="parser_quoted_redir_operator", marks=pytest.mark.mandatory),
    pytest.param("parser_quoted_heredoc_operator", ["""'<<' lim echo 1"""], id="parser_quoted_heredoc_operator", marks=pytest.mark.mandatory),

    # --- 40. (新增) 解析器: 空命令与 $? ---
    pytest.param("parser_empty_string_as_cmd", ['''""'''], id="parser_empty_string_as_cmd", marks=pytest.mark.mandatory),
    pytest.param("parser_whitespace_string_as_cmd", ['''"   "'''], id="parser_whitespace_string_as_cmd", marks=pytest.mark.mandatory),
    pytest.param("parser_multiple_empty_args", ['''echo "" '' "" ''""''""'''], id="parser_multiple_empty_args", marks=pytest.mark.mandatory),
    pytest.param("exit_status_fail_and_expand", ["/bin/cat 42", "expr $? + $?"], id="exit_status_fail_and_expand", marks=pytest.mark.mandatory),

    # --- 41. (新增) Built-in: export (高级值) ---
    pytest.param("builtin_export_value_with_space", ["export NEW=\"4 2\"", "env | grep NEW"], id="builtin_export_value_with_space", marks=pytest.mark.mandatory),
    pytest.param("builtin_export_value_with_equals", ["export NEW=4=2", "env | grep NEW"], id="builtin_export_value_with_equals", marks=pytest.mark.mandatory),

    # --- 42. (新增) Built-in: cd (权限) ---
    pytest.param("builtin_cd_permission_denied", [
        "mkdir bla_test",
        "chmod 000 bla_test",
        "cd bla_test",
        "chmod 755 bla_test",
        "rm -r bla_test"
    ], id="builtin_cd_permission_denied", marks=pytest.mark.mandatory),

    # --- 43. (新增) `unset PATH` vs `export PATH=""` (空 PATH) ---
    pytest.param("exec_builtin_after_unset_path", ["export OLD_PATH=$PATH", "unset PATH", "pwd", "export PATH=$OLD_PATH"], id="exec_builtin_after_unset_path", marks=pytest.mark.mandatory),
    pytest.param("exec_external_with_empty_path", ["export OLD_PATH=$PATH", "export PATH=\"\"", "ls", "export PATH=$OLD_PATH"], id="exec_external_with_empty_path", marks=pytest.mark.mandatory),
    pytest.param("exec_builtin_with_empty_path", ["export OLD_PATH=$PATH", "export PATH=\"\"", "pwd", "export PATH=$OLD_PATH"], id="exec_builtin_with_empty_path", marks=pytest.mark.mandatory),
    pytest.param("exec_external_with_no_value_path", ["export OLD_PATH=$PATH", "export PATH=", "ls", "export PATH=$OLD_PATH"], id="exec_external_with_no_value_path", marks=pytest.mark.mandatory),
    pytest.param("exec_cd_minus_after_unset_path", ["mkdir -p tmp_dir", "cd tmp_dir", "cd ..", "export OLD_PATH=$PATH", "unset PATH", "cd -", "export PATH=$OLD_PATH", "cd ..", "rm -rf tmp_dir"], id="exec_cd_minus_after_unset_path", marks=pytest.mark.mandatory),

    # --- 44. (新增) 权限 (126) vs 未找到 (127) (高价值) ---
    # (已注释掉)

    # --- 45. (新增) 高级管道 (SIGPIPE, FD 压力, 错误传递) ---
    pytest.param("pipe_three_stage_xargs", ["ls | wc -l | xargs echo"], id="pipe_three_stage_xargs", marks=pytest.mark.mandatory),
    pytest.param("pipe_sigpipe_test_yes_head", ["yes \"no\" | head -n 10"], id="pipe_sigpipe_test_yes_head", marks=pytest.mark.mandatory),
    pytest.param("pipe_fd_stress_test_12_cats", ["sleep 0 | cat | cat | cat | cat | cat | cat | cat | cat | cat | cat | cat"], id="pipe_fd_stress_test_12_cats", marks=pytest.mark.mandatory),
    # ("pipe_lhs_redir_fail_rhs_exec", ["grep 1 < filedoesnotexist | echo 1 | grep 1 | head -1 | cat | ls"]), # (已注释掉)
    pytest.param("pipe_env_i_wc", ["/usr/bin/env -i bash -c \"env\" | wc -l"], id="pipe_env_i_wc", marks=pytest.mark.mandatory),

    # --- 46. (新增) 管道中的子 Shell 作用域 (高价值) ---
    pytest.param("pipe_subshell_scope_export", [
        "export pipe_var=1 | echo $pipe_var",
        "echo $pipe_var"
    ], id="pipe_subshell_scope_export", marks=pytest.mark.mandatory),

    # --- 47. (新增) 解析器: 管道语法错误与转义 ---
    pytest.param("syntax_pipe_at_start", [">tmp_out | echo 1", "/bin/rm -f tmp_out"], id="syntax_pipe_at_start", marks=pytest.mark.mandatory),
    pytest.param("syntax_redir_at_end_of_pipe", ["echo 1 | >tmp_out", "/bin/rm -f tmp_out"], id="syntax_redir_at_end_of_pipe", marks=pytest.mark.mandatory),

    # --- 48. (新增) Built-in: unset (多参数) ---
    pytest.param("builtin_unset_multiple_vars", [
        "export TEST_PATH=$PATH",
        "export TEST_HOME=$HOME",
        "unset PATH HOME",
        "echo $PATH",
        "echo $HOME",
        "export PATH=$TEST_PATH",
        "export HOME=$TEST_HOME"
    ], id="builtin_unset_multiple_vars", marks=pytest.mark.mandatory),

    # --- 49. (新增) 复杂重定向与 Awk ---
    pytest.param("redir_single_quote_backslash_awk", [
        """/bin/echo '\1$42' > tmp_redir_out""",
        "ls -la | grep tmp_redir_out | awk '{print $1 $2}'",
        "cat -e tmp_redir_out",
        "rm tmp_redir_out"
    ], id="redir_single_quote_backslash_awk", marks=pytest.mark.mandatory),
]

# --- [新修改 3]: 定义 Bonus 测试用例 (50 节) ---
# 这里我们添加 marks=pytest.mark.bonus
BONUS_CASES = [
    # --- 50. (新增) Bonus: 逻辑运算符、管道与 Subshell (Advanced) ---
    pytest.param("bonus_logic_pipe_redir_fail_1", [
        "/bin/echo 42 < in | wc -l && ( /bin/echo 1 2 3 4 > tmp_out || /bin/echo 2 > tmp_out_2 )",
        "cat tmp_out",
        "/bin/rm -f tmp_out tmp_out_2"
    ], id="bonus_logic_pipe_redir_fail_1", marks=pytest.mark.bonus),

    pytest.param("bonus_logic_pipe_redir_fail_2", [
        "grep 42 < in | wc -l && ( /bin/echo 1 2 3 4 > tmp_out || /bin/echo 2 > tmp_out_2 )",
        "cat tmp_out",
        "/bin/rm -f tmp_out tmp_out_2"
    ], id="bonus_logic_pipe_redir_fail_2", marks=pytest.mark.bonus),

    pytest.param("bonus_syntax_ambiguous_redir", [
        "grep 42 < in | wc -l && ( /bin/echo 1 2 3 4 > tmp_out || /bin/echo 2 > tmp_out >> tmp_out tmp_out )",
        "echo $?",
        "/bin/rm -f tmp_out"
    ], id="bonus_syntax_ambiguous_redir", marks=pytest.mark.bonus),

    pytest.param("bonus_pipe_subshell_and_fail", [
        "(echo 1 && echo 2) | (grep 1 && grep 2)",
        "echo $?"
    ], id="bonus_pipe_subshell_and_fail", marks=pytest.mark.bonus),

    pytest.param("bonus_pipe_read_and_cat", [
        "(printf \"Hello\\nWorld\\n\") | (/usr/bin/read -n 3 && cat)"
    ], id="bonus_pipe_read_and_cat", marks=pytest.mark.bonus),

    pytest.param("bonus_pipe_read_and_grep_success", [
        "(echo 1 && echo 2) | (/usr/bin/read -n 1 && grep 2)",
        "echo $?"
    ], id="bonus_pipe_read_and_grep_success", marks=pytest.mark.bonus),

    pytest.param("bonus_pipe_read_and_grep_fail", [
        "(echo 1 && echo 2) | (/usr/bin/read -n 1 && grep 1)",
        "echo $?"
    ], id="bonus_pipe_read_and_grep_fail", marks=pytest.mark.bonus),

    pytest.param("bonus_pipe_or_short_circuit", [
        "/bin/echo 42 | /bin/echo 42 < nofile || (/bin/echo 42)"
    ], id="bonus_pipe_or_short_circuit", marks=pytest.mark.bonus),

    pytest.param("bonus_pipe_and_exec", [
        "/bin/echo 42 | /bin/echo 42 && (/bin/echo 42)"
    ], id="bonus_pipe_and_exec", marks=pytest.mark.bonus),

    pytest.param("bonus_export_or_and_precedence", [
        "export bla='||' || echo 42 && echo 43"
    ], id="bonus_export_or_and_precedence", marks=pytest.mark.bonus),

    # --- 51. (新增) Bonus: 通配符 / Globbing (*) 陷阱 ---
    # 测试: Globbing 歧义 (Ambiguous Redirect)
    # Bash 行为: 当 glob (*) 匹配到多个文件时, 用于重定向 (>) 是错误的。
    # 预期: Bash 报错 "ambiguous redirect", $? = 1
    pytest.param("bonus_glob_ambiguous_redirect", [
        "touch ./outfiles/a.txt ./outfiles/b.txt",
        "echo hi > ./outfiles/*.txt",
        "echo $?",
        "/bin/rm -f ./outfiles/a.txt ./outfiles/b.txt"
    ], id="bonus_glob_ambiguous_redirect", marks=pytest.mark.bonus),

    # 测试: Globbing 不匹配隐藏文件 (dot files)
    # 预期: 'echo *' 只应输出 'visible_file', 'echo .*' 应输出 '.hidden_file'
    # pytest.param("bonus_glob_hidden_files", [
    #     "touch .hidden_file visible_file",
    #     "echo *",
    #     "echo .*",
    #     "/bin/rm -f .hidden_file visible_file"
    # ], id="bonus_glob_hidden_files", marks=pytest.mark.bonus),

    # 测试: Globbing 和字段分割
    # 预期: * 展开为 "file with spaces", 这*不应该*被再次分割为 3 个参数。
    # 'ls' 应该成功找到这个文件。
    pytest.param("bonus_glob_field_splitting", [
        "touch \"file with spaces\"",
        "ls -l *", # 应该只列出一个文件
        "/bin/rm -f \"file with spaces\""
    ], id="bonus_glob_field_splitting", marks=pytest.mark.bonus),

    # --- 52. (新增) Bonus: 子 Shell ( ) 隔离性与 exit ---
    # 测试: 子 Shell ( ) 中的 exit *只*退出子 Shell
    # 预期: 'subshell_end' 不应被打印。
    #       $? 必须是 123 (来自子 shell 的 exit code)。
    # pytest.param("bonus_subshell_exit_isolation", [
    #     "echo \"before\"",
    #     "(echo \"subshell_start\"; exit 123; echo \"subshell_end\")",
    #     "echo $?"
    # ], id="bonus_subshell_exit_isolation", marks=pytest.mark.bonus),

    # 测试: 子 Shell ( ) 中的 cd 隔离性
    # 预期: 第一个 pwd 和第三个 (Main) pwd 必须相同。
    # pytest.param("bonus_subshell_cd_isolation", [
    #     "pwd",
    #     "(cd /; echo \"Subshell PWD: $(pwd)\")",
    #     "echo \"Main PWD: $(pwd)\""
    # ], id="bonus_subshell_cd_isolation", marks=pytest.mark.bonus),

    # 测试: 子 Shell ( ) 中的 env 隔离性 (export / unset)
    # 预期: A=2 (subshell) -> A=1 (main) -> B= (main-empty)
    # pytest.param("bonus_subshell_env_isolation", [
    #     "export A=1 B=3",
    #     "(export A=2; unset B; echo \"Subshell A: $A B: $B\")",
    #     "echo \"Main A: $A B: $3\""
    # ], id="bonus_subshell_env_isolation", marks=pytest.mark.bonus),

    # 测试: 空的子 Shell ( )
    # 预期: Bash 报 'syntax error near unexpected token `)'' , $? = 2
    pytest.param("bonus_subshell_empty", [
        "()",
        "echo $?"
    ], id="bonus_subshell_empty", marks=pytest.mark.bonus),

    # 测试: 只有重定向的子 Shell
    # 预期: 成功创建文件 'redir_only', $? = 0
    pytest.param("bonus_subshell_redir_only", [
        "(> redir_only)",
        "ls redir_only",
        "echo $?",
        "/bin/rm -f redir_only"
    ], id="bonus_subshell_redir_only", marks=pytest.mark.bonus),

    # --- 53. (新增) Bonus: 逻辑运算符优先级与解析器 ---
    # 测试: 逻辑运算符优先级 (&& 和 || 优先级相同, 从左到右结合)
    # Bash 行为: (true || false) && false  ->  true && false  ->  false
    # (如果 && 优先, 则: true || (false && false) -> true || false -> true)
    # 预期: 最终结果为 false, $? = 1
    pytest.param("bonus_logic_precedence_left_to_right", [
        "true || false && false",
        "echo $?"
    ], id="bonus_logic_precedence_left_to_right", marks=pytest.mark.bonus),

    # 测试: 被引号包裹的逻辑运算符 (不是操作符)
    # 预期: 'echo' 接收 5 个参数: "1", "||", "2", "&&", "3"
    pytest.param("bonus_parser_quoted_operators", [
        "echo 1 \"||\" 2 \"&&\" 3"
    ], id="bonus_parser_quoted_operators", marks=pytest.mark.bonus),

    # 测试: 逻辑运算符与管道的复杂交互
    # 预期: (echo 1 | grep 0) 失败, $?=1
    #       || 触发, (echo 2 | grep 2) 执行
    #       (echo 2 | grep 2) 成功, $?=0
    #       整个命令链 $? = 0
    pytest.param("bonus_logic_with_pipes", [
        "(echo 1 | grep 0) || (echo 2 | grep 2)",
        "echo $?"
    ], id="bonus_logic_with_pipes", marks=pytest.mark.bonus),
]

# --- [新修改 4]: 定义 Mandatory Signal 测试用例 ---
# 同样标记为 mandatory
MANDATORY_SIGNAL_CASES = [
    # Test Ctrl-C (SIGINT) at an empty prompt
    # pytest.param("signal_ctrl_c_prompt", ["SIGINT_PROMPT", "echo $?"], id="signal_ctrl_c_prompt", marks=pytest.mark.mandatory),

    # Test Ctrl-C (SIGINT) during a running command
    # pytest.param("signal_ctrl_c_sleep", ["sleep 5", "SIGINT_CMD", "echo $?"], id="signal_ctrl_c_sleep", marks=pytest.mark.mandatory),

    # Test Ctrl-\ (SIGQUIT) at an empty prompt
    # pytest.param("signal_ctrl_quit_prompt", ["SIGQUIT_PROMPT", "echo 'still here'"], id="signal_ctrl_quit_prompt", marks=pytest.mark.mandatory),

    # Test Ctrl-\ (SIGQUIT) during a running command
    # pytest.param("signal_ctrl_quit_sleep", ["sleep 5", "SIGQUIT_CMD", "echo $?"], id="signal_ctrl_quit_sleep", marks=pytest.mark.mandatory),

    # Test Ctrl-C (SIGINT) during a heredoc
    # pytest.param("signal_ctrl_c_heredoc", ["cat << EOF", "some input", "SIGINT_HEREDOC", "echo 'should run'"], id="signal_ctrl_c_heredoc", marks=pytest.mark.mandatory),

    # Test Ctrl-D (EOF) at an empty prompt
    # pytest.param("signal_ctrl_d_empty_prompt", ["SIGEOF_PROMPT"], id="signal_ctrl_d_empty_prompt", marks=pytest.mark.mandatory),

]

# --- 你的所有辅助函数 (run_minishell_interactive, run_bash_interactive, _normalize_output) ---
# --- (保持不变, 在此省略) ---

def _normalize_output(raw_output: str, commands: list[str]) -> str:
    """
    Cleans the raw output for accurate comparison.
    (Fixed version to handle minishell's prefixed output, bash's heredoc echo,
    and PTY command echo from bash:)
    """
    # Detect if this is a heredoc test
    is_heredoc_test = any("<<" in cmd for cmd in commands)

    # Remove ANSI escape codes
    ansi_escape_regex = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    clean_output = ansi_escape_regex.sub('', raw_output)

    result_lines = []
    prompts_to_ignore = ["minishell$", "bash-test-prompt$"]

    # --- [修改 1] ---
    # 创建一个 commands 的 set，用于 O(1) 复杂度的快速查找。
    command_set = set(cmd.strip() for cmd in commands)
    # --- [修改结束] ---


    for line in clean_output.splitlines():
        # 过滤 "Broken pipe"
        if "Broken pipe" in line:
            continue

        stripped_line = line.strip()

        # --- [修改 2 - 移除] ---
        # 我们不再在这里检查 command_set，因为 bash 的回显可能带有 "bash: " 前缀
        # if stripped_line in command_set:
        #     continue
        # --- [修改结束] ---

        if not stripped_line:
            continue

        if stripped_line == "exit":
            continue

        # 检查是否是提示符行 (e.g., "minishell$ echo hi")
        is_prompt_line = False
        for p in prompts_to_ignore:
            if stripped_line.startswith(p):
                is_prompt_line = True
                break
        if is_prompt_line:
            continue

        # 处理行尾的提示符 (e.g., "outputminishell$")
        output_part = stripped_line
        prompt_index = -1
        for p in prompts_to_ignore:
            found_index = stripped_line.find(p)
            if found_index != -1 and (prompt_index == -1 or found_index < prompt_index):
                prompt_index = found_index

        if prompt_index != -1:
            output_part = stripped_line[:prompt_index]

        # 剥离 heredoc 的 `>` 字符
        final_line = output_part.lstrip('> ').strip()

        if not final_line:
            continue

        # 清理错误信息或 PTY 回显的前缀
        if final_line.startswith("bash: "):
            final_line = final_line[6:]
        elif final_line.startswith("minishell: "):
            final_line = final_line[11:]

        # --- [修改 3 - 新增] ---
        # 在剥离了 "bash: " 或 "minishell: " (如果有的话) 之后
        # 我们才检查这一行是否是 PTY 的命令回显
        # 我们需要再次 .strip() 因为 final_line[6:] 之后可能
        # (虽然不太可能) 有前导空格
        if final_line.strip() in command_set:
            continue
        # --- [修改结束] ---

        final_line = final_line.replace('`', "'")
        result_lines.append(final_line)

    # --- Heredoc 逻辑 (保持不变) ---
    if is_heredoc_test and len(result_lines) > 1:
        delimiter_to_find = "EOF"
        for cmd in commands:
            if "<<" in cmd:
                try:
                    part_after = cmd.split("<<", 1)[1]
                    delimiter_word = re.split(r'[\s|<>]+', part_after.lstrip())[0]
                    delimiter_to_find = delimiter_word.replace("'", "").replace("\"", "")
                    break
                except (IndexError, AttributeError):
                    pass

        eof_index = -1
        try:
            eof_index = result_lines.index(delimiter_to_find)
        except ValueError:
            pass # Not found

        if eof_index != -1 and eof_index + 1 < len(result_lines):
            return result_lines[eof_index + 1]

        if len(result_lines) > 0:
             # Fallback
            return result_lines[-1]

    return "\n".join(result_lines)

# --- Helper Function for Minishell Interactive Testing ---
def run_minishell_interactive(exec_path: str, commands: list[str], timeout: int = 5, cwd: Path = None):
    PROMPT = r"minishell\$\s"
    HEREDOC_PROMPT = r">\s" # The prompt for heredoc input
    full_output = ""

    in_heredoc = False
    heredoc_delimiter = ""

    try:
        child = pexpect.spawn(exec_path, timeout=timeout, encoding='utf-8', cwd=str(cwd) if cwd else None)
        child.expect(PROMPT)
        full_output += child.before + child.after

        for i, command in enumerate(commands):
            # --- 1. Signal Handling Logic ---
            if command == "SIGINT_PROMPT":
                child.sendintr() # Send Ctrl-C (SIGINT)
                child.expect(PROMPT)
                full_output += child.before + child.after
            elif command == "SIGINT_CMD":
                child.sendintr() # Send Ctrl-C to interrupt command
                child.expect(PROMPT)
                full_output += child.before + child.after

            # --- (已修改) 与 bash 保持一致的健壮性修复 ---
            elif command == "SIGINT_HEREDOC":
                child.sendintr() # 1. Send Ctrl-C to interrupt heredoc
                child.expect(PROMPT) # 2. Expect it to cancel and return to main prompt
                full_output += child.before + child.after
                in_heredoc = False # 3. Exit heredoc state

                # 4. (新增) Flush the TTY state
                child.sendline("")
                child.expect(PROMPT) # 5. Wait for the second prompt
                full_output += child.before + child.after

            elif command == "SIGQUIT_PROMPT":
                child.sendcontrol('\\') # Send Ctrl-\ (SIGQUIT)
                pass # Expect no change, no new prompt

            elif command == "SIGQUIT_CMD":
                child.sendcontrol('\\') # Send Ctrl-\ to interrupt command
                child.expect(PROMPT) # Expect it to quit and return to main prompt
                full_output += child.before + child.after
            elif command == "SIGEOF_PROMPT":
                child.sendcontrol('d') # Send Ctrl-D (EOF)
                child.expect(pexpect.EOF) # Expect the shell to exit
                full_output += child.before
                break # Shell has exited, stop sending commands

            # --- 2. Regular Command Handling ---
            else:
                child.sendline(command)

                if in_heredoc and command == heredoc_delimiter:
                    in_heredoc = False
                    heredoc_delimiter = ""
                    child.expect(PROMPT) # After delimiter, expect main prompt
                    full_output += child.before + child.after

                # --- (已修改) 使用更健壮的解析器 ---
                elif "<<" in command:
                    in_heredoc = True
                    try:
                        # 1. Get everything after '<<'
                        part_after = command.split("<<", 1)[1]
                        # 2. Find the delimiter word
                        delimiter_word = re.split(r'[\s|<>]+', part_after.lstrip())[0]
                        # 3. Remove quotes
                        heredoc_delimiter = delimiter_word.replace("'", "").replace("\"", "")

                        if not heredoc_delimiter: # Handle "cat <<"
                             heredoc_delimiter = "EOF" # Fallback

                    except (IndexError, AttributeError):
                        heredoc_delimiter = "EOF" # Fallback

                    try:
                        index = child.expect([HEREDOC_PROMPT, PROMPT])
                        full_output += child.before + child.after
                        if index == 1: # Syntax error or immediate failure
                            in_heredoc = False
                    except pexpect.exceptions.TIMEOUT:
                        child.expect(PROMPT)
                        full_output += child.before + child.after
                        in_heredoc = False # Failed

                elif in_heredoc:
                    child.expect(HEREDOC_PROMPT) # Expect *another* heredoc prompt
                    full_output += child.before + child.after

                elif ("sleep" in command) and (i + 1 < len(commands)) and ("_CMD" in commands[i+1]):
                    pass # Do NOT expect. Loop to next command to send signal immediately.

                else:
                    child.expect(PROMPT)
                    full_output += child.before + child.after

        # --- 3. Final Exit ---
        if "SIGEOF_PROMPT" not in commands:
            child.sendline("exit")
            child.expect(pexpect.EOF)
            full_output += child.before

    except (pexpect.exceptions.TIMEOUT, pexpect.exceptions.EOF) as e:
        if "SIGEOF_PROMPT" in commands and isinstance(e, pexpect.exceptions.EOF):
            pass # This is a successful test
        else:
            pytest.fail(f"Minishell failed: {type(e).__name__}\nCommands:\n{commands}\nOutput:\n{full_output}")

    child.close()
    return (full_output, child.exitstatus)

# --- Helper Function for Bash Interactive Testing ---
def run_bash_interactive(commands: list[str], timeout: int = 5, cwd: Path = None):
    BASH_PROMPT_STR = "bash-test-prompt$"
    BASH_PROMPT_RE = r"bash-test-prompt\$\s"
    HEREDOC_PROMPT = r">\s"
    full_output = ""

    in_heredoc = False
    heredoc_delimiter = ""

    try:
        child = pexpect.spawn('bash', ['--norc', '--noprofile'], timeout=timeout, encoding='utf-8', cwd=str(cwd) if cwd else None)

        child.sendline(f"PS1='{BASH_PROMPT_STR} '")
        child.expect(BASH_PROMPT_RE)

        child.sendline("")
        child.expect(BASH_PROMPT_RE)
        full_output = ""

        for i, command in enumerate(commands):
            # --- 1. Signal Handling Logic ---
            if command == "SIGINT_PROMPT":
                child.sendintr()
                child.expect(BASH_PROMPT_RE)
                full_output += child.before + child.after
            elif command == "SIGINT_CMD":
                child.sendintr()
                child.expect(BASH_PROMPT_RE)
                full_output += child.before + child.after
            elif command == "SIGINT_HEREDOC":
                child.sendintr() # 1. Send Ctrl-C to interrupt
                child.expect(BASH_PROMPT_RE) # 2. Wait for the first prompt
                full_output += child.before + child.after
                in_heredoc = False # 3. Reset state

                # 4. Send an empty line to 'flush' the TTY state
                child.sendline("")
                child.expect(BASH_PROMPT_RE) # 5. Wait for the second prompt
                full_output += child.before + child.after

            elif command == "SIGQUIT_PROMPT":
                child.sendcontrol('\\')
                pass # Bash ignores this

            elif command == "SIGQUIT_CMD":
                child.sendcontrol('\\')
                child.expect(BASH_PROMPT_RE)
                full_output += child.before + child.after
            elif command == "SIGEOF_PROMPT":
                child.sendcontrol('d')
                child.expect(pexpect.EOF)
                full_output += child.before
                break

            # --- 2. Regular Command Handling ---
            else:
                child.sendline(command)

                if in_heredoc and command == heredoc_delimiter:
                    in_heredoc = False
                    heredoc_delimiter = ""
                    child.expect(BASH_PROMPT_RE) # After delimiter, expect main prompt
                    full_output += child.before + child.after

                # --- (已修改) 使用更健壮的解析器 ---
                elif "<<" in command:
                    in_heredoc = True
                    try:
                        # 1. Get everything after '<<'
                        part_after = command.split("<<", 1)[1]
                        # 2. Find the delimiter word
                        delimiter_word = re.split(r'[\s|<>]+', part_after.lstrip())[0]
                        # 3. Remove quotes
                        heredoc_delimiter = delimiter_word.replace("'", "").replace("\"", "")

                        if not heredoc_delimiter: # Handle "cat <<"
                             heredoc_delimiter = "EOF" # Fallback

                    except (IndexError, AttributeError):
                        heredoc_delimiter = "EOF" # Fallback

                    try:
                        index = child.expect([HEREDOC_PROMPT, BASH_PROMPT_RE])
                        full_output += child.before + child.after
                        if index == 1:
                            in_heredoc = False
                    except pexpect.exceptions.TIMEOUT:
                        child.expect(BASH_PROMPT_RE)
                        full_output += child.before + child.after
                        in_heredoc = False

                elif in_heredoc:
                    child.expect(HEREDOC_PROMPT) # Expect *another* heredoc prompt
                    full_output += child.before + child.after

                elif ("sleep" in command) and (i + 1 < len(commands)) and ("_CMD" in commands[i+1]):
                    pass # Do NOT expect.

                else:
                    child.expect(BASH_PROMPT_RE)
                    full_output += child.before + child.after

        # --- 3. Final Exit ---
        if "SIGEOF_PROMPT" not in commands:
            child.sendline("exit")
            child.expect(pexpect.EOF)
            full_output += child.before

    except (pexpect.exceptions.TIMEOUT, pexpect.exceptions.EOF) as e:
        if "SIGEOF_PROMPT" in commands and isinstance(e, pexpect.exceptions.EOF):
            pass # Successful Ctrl-D test
        else:
            pytest.fail(f"Bash (reference) failed: {type(e).__name__}\nCommands:\n{commands}\nOutput:\n{full_output}")

    child.close()
    return (full_output, child.exitstatus)

# --- [新修改 5]: 组合所有测试列表 ---
ALL_TEST_CASES = MANDATORY_CASES + BONUS_CASES + MANDATORY_SIGNAL_CASES

# --- [新修改 6]: 你的 parametrize 装饰器 (保持不变) ---
# pytest.param 会自动解包到 "test_id" 和 "commands"
@pytest.mark.parametrize("test_id, commands", ALL_TEST_CASES)
def test_interactive_comparison(minishell_exec, tmp_test_dir, test_id, commands):

    # ... (你测试函数的剩余部分保持不变) ...
    # ... (m_raw_output, b_raw_output, _normalize_output, assert ...) ...
    m_raw_output, m_exit_code = run_minishell_interactive(
        minishell_exec, commands, cwd=tmp_test_dir
    )

    b_raw_output, b_exit_code = run_bash_interactive(
        commands, cwd=tmp_test_dir
    )

    m_clean_output = _normalize_output(m_raw_output, commands)
    b_clean_output = _normalize_output(b_raw_output, commands)

    # --- Specialized Cleanup ---
    if "signal_ctrl_c" in test_id:
        # Bash outputs "^C" when interrupted at the prompt, minishell might not.
        m_clean_output = m_clean_output.replace("^C", "").strip()
        b_clean_output = b_clean_output.replace("^C", "").strip()

    if "signal_ctrl_quit_sleep" in test_id:
        # Bash outputs "Quit: 3", minishell might just quit.
        m_clean_output = re.sub(r"Quit(:\s*3)?", "", m_clean_output).strip()
        b_clean_output = re.sub(r"Quit(:\s*3)?", "", b_clean_output).strip()

    if "signal_ctrl_quit_prompt" in test_id:
        # Bash does nothing, minishell might do nothing.
        # We just want to ensure the final output (e.g. "still here") matches.
        pass

    assert m_clean_output == b_clean_output, (
        f"Test '{test_id}' failed due to different output.\n\n"
        f"--- MINISHELL CLEANED OUTPUT ---\n{m_clean_output}\n"
        f"--------------------------------\n\n"
        f"--- BASH (EXPECTED) CLEANED ---\n{b_clean_output}\n"
        f"-------------------------------"
    )

    if test_id == "signal_ctrl_d_empty_prompt":
        assert m_exit_code == b_exit_code, (
            f"Test '{test_id}' (Ctrl-D) failed final exit code.\n"
            f"Minishell exited with: {m_exit_code}\n"
            f"Bash exited with: {b_exit_code}"
        )
    else:
        # For all other tests, we compare the exit code of the *spawned process*
        # (which is 0 if it exited cleanly via 'exit')
        # This isn't comparing $?, but rather if the shell itself crashed.
        # The $? checks are handled by the normalized output comparison.
        assert m_exit_code == b_exit_code, (
            f"Test '{test_id}' failed due to different final exit codes.\n"
            f"Minishell exited with: {m_exit_code}\n"
            f"Bash exited with: {b_exit_code}"
        )
