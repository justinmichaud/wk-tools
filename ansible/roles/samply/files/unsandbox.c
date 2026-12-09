/* wk's samply role builds this on a Mac as libunsandbox.dylib, which `wk samply` inserts into MiniBrowser alone (through
 * unsandbox-exec.c) so that samply records the app's own process.
 *
 * MiniBrowser.app is signed with com.apple.security.app-sandbox (upstream's MiniBrowser.entitlements). A sandboxed app
 * enters its sandbox from libSystem's initializer (libsystem_secinit), before any inserted library's constructor runs;
 * samply's library registers from such a constructor by looking up samply's Mach service by name, which the sandbox
 * denies, and it gives up silently: the profile then held the web processes and not the app (tolken, macOS 27.2.1,
 * samply 0.13.1, 2026-12-09). Interposed calls are bound before any initializer runs, so the sandbox's one entry, the
 * "Sandbox" MAC policy's call 0 (its profile set), is skipped here; its other calls (checks, extensions) pass through.
 * The web processes are not given this library and enter their own sandboxes as ever. */
#include <stdio.h>
#include <string.h>
#include <unistd.h>

extern int __mac_syscall(const char *policy, int call, void *arg);

static int unsandboxed(const char *policy, int call, void *arg)
{
    if (policy && !strcmp(policy, "Sandbox") && call == 0) {
        static const char said[] = "wk: the app's sandbox is not entered, so samply records its process\n";
        write(2, said, sizeof said - 1);
        return 0;
    }
    return __mac_syscall(policy, call, arg);
}

__attribute__((used)) static const struct { const void *replacement, *replacee; } interposers[]
    __attribute__((section("__DATA,__interpose"))) = { { (const void *)unsandboxed, (const void *)__mac_syscall } };
