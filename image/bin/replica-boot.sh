# Sourced, never executed — so no `exit` here, it would kill the caller's shell.
#
# Reached two ways, because the harnesses differ: Harbor's Docker environment
# execs `bash -c`, which sources $BASH_ENV, and Fystash execs `bash -lc`, which
# sources /etc/profile.d instead. Either way the first command run in the
# container brings the reference app up.
if [ ! -e /run/replica.started ]; then
    sudo -n /usr/local/sbin/start-reference >/dev/null 2>&1 || true
fi
