"""The project's names (project.json), the build presets and the Tools/Scripts command lines, each run from the
checkout. WebKit is named here and nowhere else."""

import dataclasses
import hashlib
import json
import os
import re

from wk.core.act import die
from wk.core.vars import VARS

with open(os.path.join(os.path.dirname(__file__), "project.json")) as _f:
    PROJECT = json.load(_f)

CMAKE, XCODE, YOCTO, BUILDROOT = "cmake", "xcode", "yocto", "buildroot"
IMAGES = (YOCTO, BUILDROOT)       # a board's image, which `wk build` alone makes
LINUX, MAC = ("linux",), ("mac",)

# Without CMAKE_Swift_NUM_THREADS=1 one ninja job runs a swift-frontend per core (measured: nine at 1.7 GB in gtk-debug).
# CLANGD_AUTO_SETUP is upstream's clangd setup (Tools/clangd, WebKitCommon.cmake, 2024-08): the build writes `.clangd`
# from Tools/clangd/clangd-config.yaml.tpl into the checkout (headers parsed with config.h included, unified sources
# left out of the index), a compile database with every real source file in place of the unified ones under the
# build's DeveloperTools/, and a `compile_commands.json` symlink in the checkout to the first of the candidates
# `update-compile-commands-symlink.conf` names (CLANGD_CONF, which `wk build` writes: the preset built last first).
# Its default is on only in a WebKitBuild/ inside the checkout, which a workspace's build is not; it needs the
# compile database exported, which upstream's `dev` preset has and a Linux build is told. The three are targets a
# jsc-only build names beside jsc (CLANGD_TARGETS); a port's `all` has them.
COMMON = "-DDEVELOPER_MODE=ON -DUSE_VULKAN=OFF -DENABLE_THUNDER=OFF -DCMAKE_Swift_NUM_THREADS=1 -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DCLANGD_AUTO_SETUP=ON"
CLANGD_TARGETS = "UpdateClangdConf UpdateCompileCommandsSymlink"
CLANGD_CONF = "update-compile-commands-symlink.conf"
# wk's one deliberate difference from upstream --release: a release build keeps its symbols for profiling and
# debugging, so it is not byte-identical to EWS's Release. CMake's RelWithDebInfo is -O2 where Release is -O3, so the
# flags are pinned; WebKitCommon.cmake computes DEBUG_FISSION's default before DEVELOPER_MODE is set, so it is stated.
RELEASE = ('-DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_C_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG"'
           ' -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG" -DDEBUG_FISSION=ON')
SLOPPINESS = "pch_defines,time_macros,include_file_mtime,include_file_ctime"
# A Mac's jsc presets are upstream's CMake presets (CMakePresets.json: `mac-dev-release` is -O3 -DNDEBUG -g, so the
# symbols are upstream's there), with this file of wk's included at the top of the project: it gives ccache the
# sloppiness a public SDK's -ivfsoverlay needs (none of the compiles was cacheable without it), and stops every
# JavaScriptCore compile waiting for LLIntAssembly.h. It is beside this module, so in the server's tools checkout.
FAST_BUILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webkit-fast-build.cmake")
# cmake, ninja and ccache are not Xcode's: a Mac's setup fetches each project's own release, pinned, into the cache (the
# xcode role's tools.yml). Each one's program under its directory there, cmake's inside its application.
MAC_TOOLS = {"cmake": "CMake.app/Contents/bin/cmake", "ninja": "ninja", "ccache": "ccache"}
SOFTWARE_GL = ["LIBGL_ALWAYS_SOFTWARE=1", "GALLIUM_DRIVER=llvmpipe", "WEBKIT_DISABLE_DMABUF_RENDERER=1"]


@dataclasses.dataclass(frozen=True)
class Preset:
    """`flags` are the port and configuration every script takes; `products` is its build's WEBKIT_OUTPUTDIR under the
    workspace's build/."""
    name: str
    kinds: tuple
    system: str
    script: str
    flags: tuple
    products: str
    cmake: str = ""
    jsc_only: bool = False
    pgo: str = None            # a profile-guided build of this plain preset (lib/wk/bench/pgo.py): three tasks, one a phase

    @property
    def mb_per_job(self):
        """Measured peak of one compile job: 1536 MB JSC-only CMake, 4608 MB the other CMake ports, 3072 MB Xcode. An
        image's bitbake jobs are budgeted as a port's compile (unmeasured: the first image on moose says)."""
        if self.system == XCODE:
            return 3072
        return 1536 if self.jsc_only else 4608


PRESETS = (
    Preset("jsc-debug", LINUX, CMAKE, "build-webkit", ("--jsc-only", "--debug"), "JSCOnly/Debug", jsc_only=True),
    Preset("jsc-debug", MAC, CMAKE, "cmake", ("--debug",), "cmake-mac/Debug", "--preset mac-dev-debug", jsc_only=True),
    Preset("jsc-release", LINUX, CMAKE, "build-webkit", ("--jsc-only", "--release"), "JSCOnly/Release", RELEASE, jsc_only=True),
    Preset("jsc-release", MAC, CMAKE, "cmake", ("--release",), "cmake-mac/Release", "--preset mac-dev-release", jsc_only=True),
    Preset("gtk-debug", LINUX, CMAKE, "build-webkit", ("--gtk", "--debug"), "GTK/Debug"),
    Preset("gtk-release", LINUX, CMAKE, "build-webkit", ("--gtk", "--release"), "GTK/Release", RELEASE),
    Preset("wpe-release", LINUX, CMAKE, "build-webkit", ("--wpe", "--release"), "WPE/Release", RELEASE + " -DENABLE_WPE_PLATFORM=ON"),
    Preset("mac-debug", MAC, XCODE, "build-webkit", ("--debug",), "Debug"),
    Preset("mac-release", MAC, XCODE, "build-webkit", ("--release",), "Release"),
    # The performance builds (PLAN.md K20; the person, 2026-12-04: all perf builds are PGO builds): the plain preset's flags,
    # built by three tasks of lib/wk/bench/pgo.py (instrumented, the collection, measured with full LTO), its products
    # beside the plain ones.
    Preset("jsc-release-pgo", LINUX, CMAKE, "build-webkit", ("--jsc-only", "--release"), "JSCOnly/Release-pgo", RELEASE, jsc_only=True, pgo="jsc-release"),
    Preset("jsc-release-pgo", MAC, CMAKE, "cmake", ("--release",), "cmake-mac/Release-pgo", "--preset mac-dev-release", jsc_only=True, pgo="jsc-release"),
    Preset("mac-release-pgo", MAC, XCODE, "build-webkit", ("--release",), "Release-pgo", pgo="mac-release"),
    # A 64-bit bench board's (PLAN.md K21b-7; the person, Q14: "PGO is only needed for 64-bit"): built for a board alone
    # (`--on <board>` whose arch= is arm64), its collection on the board.
    Preset("wpe-release-pgo", LINUX, CMAKE, "build-webkit", ("--wpe", "--release"), "WPE/Release-pgo", RELEASE + " -DENABLE_WPE_PLATFORM=ON", pgo="wpe-release"),
    # The boards' images (PLAN.md K21b-2): a target of upstream's Tools/yocto/targets.conf, its SDK and then its image built
    # by upstream's cross-toolchain-helper with wk's image extras, on a Linux server in the SDK container. One image per
    # board and width hosts every WebKit (AB-STATUS.md K21b, the matrix). The flag is what the helper and build-webkit take.
    Preset("image-rpi5-64", LINUX, YOCTO, "cross-toolchain-helper", ("--cross-target=rpi5-64bits-mesa",), "image-rpi5-64"),
    Preset("image-rpi4-64", LINUX, YOCTO, "cross-toolchain-helper", ("--cross-target=rpi4-64bits-mesa",), "image-rpi4-64"),
    Preset("image-rpi4-32", LINUX, YOCTO, "cross-toolchain-helper", ("--cross-target=rpi4-32bits-mesa",), "image-rpi4-32"),
    Preset("image-rpi3-32", LINUX, YOCTO, "cross-toolchain-helper", ("--cross-target=rpi3-32bits-mesa",), "image-rpi3-32"),
    # The Pi 5's 32-bit userland (PLAN.md K21b-9): upstream has no such target, so wk's patch 0002 (patches/) adds
    # rpi5-32bits-mesa to the checkout's Tools/yocto, applied by the image's task as by every build.
    Preset("image-rpi5-32", LINUX, YOCTO, "cross-toolchain-helper", ("--cross-target=rpi5-32bits-mesa",), "image-rpi5-32"),
    # The Pi 3's and the Pi 4's Buildroot images (PLAN.md K21b-9; the person, Q24: the WPE project's fork,
    # WebPlatformForEmbedded/buildroot, branch `wpe`): a defconfig of wk's external tree (lib/wk/bench/buildroot/), built
    # in a container of its own, the WebKit the workspace's checkout. The flag is the defconfig.
    Preset("image-rpi3-32-buildroot", LINUX, BUILDROOT, "make", ("raspberrypi3_wpe_2_46_cog_defconfig",), "image-rpi3-32-buildroot"),
    Preset("image-rpi4-32-buildroot", LINUX, BUILDROOT, "make", ("raspberrypi4_wpe_2_46_cog_defconfig",), "image-rpi4-32-buildroot"),
)


def owns(origin):
    """Whether a checkout whose origin is the address `origin` is WebKit's, read as GitHub reads one: in any case, with
    `.git` or without, over HTTPS or by either ssh form. The presets, the scripts, the mirror and git-webkit are for
    such a workspace alone."""
    def key(url):
        url = re.sub(r"^(https://|ssh://[^@/]+@|[^@/]+@)", "", url.lower().rstrip("/")).replace(":", "/", 1)
        return url[:-len(".git")] if url.endswith(".git") else url
    return bool(origin) and key(origin) == key(PROJECT["upstream"])


def names(kind=None):
    return list(dict.fromkeys(p.name for p in PRESETS if kind is None or kind in p.kinds))


def presets_help():
    """The presets and the kind of server each builds on, for the help of a command that takes one."""
    width = max(len(name) for name in names())
    return ["presets:"] + ["  %-*s  builds on %s" % (width, name, " and ".join(k for p in PRESETS if p.name == name for k in p.kinds))
                           for name in names()]


def resolve(name, kind):
    found = [p for p in PRESETS if p.name == name]
    if not found:
        die("no preset named %s: the presets are %s" % (name, ", ".join(names())))
    here = [p for p in found if kind in p.kinds]
    if not here:
        die("%s builds on a %s server, and this one is %s: the presets that build here are %s"
            % (name, " or ".join(k for p in found for k in p.kinds), kind, ", ".join(names(kind))))
    return here[0]


def image(preset, command):
    """Refuse a board's image preset to any command but `wk build`: it is no WebKit to run, test or measure."""
    if preset.system in IMAGES and command != "build":
        die("%s is a board's image, which `wk build` alone makes: `wk %s` takes a preset of WebKit's" % (preset.name, command))
    return preset


def mac_tools(home):
    """{name: its program} of a Mac's pinned build tools, in the wk home's cache."""
    return {name: "%s/cache/%s-%s/%s" % (home, name, VARS["wk_%s_version" % name], under) for name, under in MAC_TOOLS.items()}


def mac_path(home):
    """The PATH of a Mac's jsc build: a task's is the system's alone, and the pinned tools' directories go after it."""
    return "PATH=" + ":".join(["/usr/bin", "/bin", "/usr/sbin", "/sbin"] + [os.path.dirname(tool) for tool in mac_tools(home).values()])


def output(preset, out):
    """The build's WEBKIT_OUTPUTDIR, under the workspace's build directory: each CMake preset has its own."""
    return "%s/%s" % (out, preset.products)


def products(preset, out):
    """Where a preset's products are, which the other scripts are given as WEBKIT_OUTPUTDIR and take whole as the product
    directory (webkitdirs.pm, usesPerConfigurationBuildDirectory). Xcode builds into SYMROOT=WEBKIT_OUTPUTDIR, under a
    directory named for the configuration."""
    if preset.system == XCODE:
        return "%s/%s" % (output(preset, out), "Debug" if "--debug" in preset.flags else "Release")
    return output(preset, out)


def build_argv(preset, home, out, jobs):
    script = "Tools/Scripts/" + preset.script
    if preset.system == XCODE:
        return ["env", "WEBKIT_OUTPUTDIR=" + output(preset, out), script] + list(preset.flags) + ["-jobs", str(jobs)]
    if preset.kinds == MAC:
        # CMake itself, as CMakePresets.json has it: build-jsc --cmake builds jsc-all, the test programs too, and takes no
        # target (13 s of a cold debug build, measured). Configured once, as build-jsc does: ninja reruns CMake when
        # its files change.
        return (["env", mac_path(home), "CCACHE_DIR=%s/ccache" % out, "sh", "-c",
                 'test -e "$0/build.ninja" && grep -qx "CLANGD_AUTO_SETUP:BOOL=ON" "$0/CMakeCache.txt" || cmake -B "$0" "$@" || exit; '
                 'exec cmake --build "$0" --target jsc --target UpdateClangdConf --target UpdateCompileCommandsSymlink -j%d' % jobs,
                 output(preset, out)] + preset.cmake.split() + ["-DCLANGD_AUTO_SETUP=ON", "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + FAST_BUILD])
    # The injected file on a jsc preset: JavaScriptCore is a shared library there, and without it no JavaScriptCore
    # compile starts until the serial LLInt chain has run, nor until every WTF object is compiled (DESIGN.md, Where wk
    # departs from upstream, has what each measured on moose).
    fast = "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + FAST_BUILD if preset.jsc_only else ""
    cmake = " ".join(filter(None, [COMMON, preset.cmake, fast]))
    # The job count is NUMBER_OF_PROCESSORS, which build-webkit makes ninja's -j. It is not in --makeargs as well: the
    # script configures again whenever an argument differs from the last build's (20 s on moose with nothing to
    # build), and the count differs whenever the free memory does.
    env = (["CC=clang", "CXX=clang++", "WEBKIT_OUTPUTDIR=" + output(preset, out)] + linux_ccache(out)
           + ["NUMBER_OF_PROCESSORS=%d" % jobs,
              "WEBKIT_NINJA_LINK_MAX=1"])   # a job is budgeted as a compile; two gtk-debug links measured 5.5 + 4.2 GB at -j3
    # A cross build: build-webkit hands itself to the helper, which keeps this environment (WEBKIT_OUTPUTDIR included:
    # the products are there whole, webkitdirs.pm usesPerConfigurationBuildDirectory), adds the target's
    # BUILD_WEBKIT_ARGS (targets.conf; a second --cmakeargs, which build-webkit appends) and sources the SDK's
    # environment, whose clang the CC above selects. No LTO: that is the PGO preset's measured phase (K21b-7).
    env += yocto_env(home, jobs) if target(preset) else []
    # A cross build's --cmakeargs takes single quotes: the helper rejoins build-webkit's argv into one bash line,
    # wrapping an argument with a space in bare double quotes (cross-toolchain-helper, maybe_quote_run_cmd), so a double
    # quote inside ends it there. `-DCMAKE_C_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG"` reached CMake as `=-O3` and every
    # flag after it was lost: the CXX flags, DEBUG_FISSION, ENABLE_WPE_PLATFORM, and a PGO preset's
    # ENABLE_LLVM_PROFILE_GENERATION, USE_PGO_PROFILE and LTO (the Pi 5's instrumented build had none, 2026-12-16).
    # build-webkit hands cmake's arguments to a shell, which reads single quotes as it read the double.
    if target(preset):
        cmake = cmake.replace('"', "'")
    # build-webkit's --use-ccache sets the WK_USE_CCACHE=YES WebKitCCache.cmake reads; without it every JSC build goes
    # cold silently. A jsc preset builds jsc alone, as a Mac's does: --makeargs is handed to ninja, which takes a target.
    jsc = ["--makeargs=jsc " + CLANGD_TARGETS] if preset.jsc_only else []
    return (["env"] + env + [script, "--no-fatal-warnings"] + (["--use-ccache"] if preset.jsc_only else [])
            + list(preset.flags) + ["--cmakeargs=" + cmake] + jsc)


BUILT = "wk-built"
# wk's patches to upstream (PLAN.md, Patches): `git format-patch` files in wk's repository, in the order of their names,
# each applied to the checkout before every build that reads what it touches (patches(): an image's, a cross build's, a
# profile-guided one's; a plain build applies none) until it lands upstream, when it is deleted here.
PATCHES = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "patches")
# Each patch of the words after it (`<name>:<sha256>`, in $d) applied fresh to the checkout. First every path a patch
# touches (`git apply --numstat`) is put back as HEAD has it: checked out from HEAD where HEAD has the file, removed where
# it does not (a file the patch adds). So the working tree differs from HEAD only by the patches, whatever was there
# before: an earlier application, of this revision of a patch or another, or a half one, or the file a patch added left
# untracked by `wk ab`'s forced checkout (STATUS.md, 2026-12-06: `git apply --check` refused a patch whose added file
# was there, and `--check --reverse` one whose other hunks the checkout had undone). Nothing else of the working tree is
# touched. Then each patch must apply; one that does not ends the build before anything is built.
# A patch whose header has a `Since: <sha> (...)` line (PLAN.md, Patches) changes what that upstream commit introduced:
# in a checkout whose HEAD does not contain the commit (git merge-base --is-ancestor; a commit not even in its objects
# is not contained either) it is skipped, and recorded as `<name>:skipped`. $pr is the record: each patch as applied or
# skipped ($r and $w are other scripts' and the loop's, $q the restore's).
APPLY = ('pr=; for w in $l; do git apply --numstat "$d/${w%%:*}" | cut -f3 | while IFS= read -r q; do '
         'if git cat-file -e "HEAD:$q" 2>/dev/null; then git checkout -q HEAD -- "$q"; else rm -f "$q"; fi || exit; '
         'done || exit; done; '
         'for w in $l; do n=${w%%:*}; '
         's=$(sed -n "s/^Since: \\([0-9a-f]*\\).*/\\1/p" "$d/$n" | head -n 1); '
         'if [ -n "$s" ] && ! git merge-base --is-ancestor "$s" HEAD 2>/dev/null; then '
         'echo "wk\'s patch $n is skipped: $c does not contain $s"; pr="$pr${pr:+ }$n:skipped"; continue; fi; '
         'if git apply --check "$d/$n" && git apply "$d/$n"; then echo "wk\'s patch $n applied"; '
         'else echo "NOT BUILT: wk\'s patch $n does not apply to $c (git status shows what differs)" >&2; exit 1; fi; '
         'pr="$pr${pr:+ }$w"; done; ')
# The commit is read as the build starts, and written once it has built, with the patches it was built with: a
# checkout changed under a running build is not what it built.
RECORD = ('c=$(git rev-parse HEAD) || exit; f=$0 p=$1 h=$2 d=$3 l=$4; shift 4; ' + APPLY
          + '"$@" || exit; printf "%s %s %s%s\\n" "$c" "$p" "$h" "${pr:+ $pr}" >"$f"')


YOCTO_TREE = "Tools/yocto/"


def patches(preset=None):
    """wk's patches for a build of `preset`, as the build records them: `<name>:<sha256>` each, in order, one string. A
    patch is applied by the builds that read what it touches and by no other, so a plain build (jsc-release, gtk-debug,
    mac-release, a cross build of a plain preset) applies none and leaves the checkout as it found it (the person,
    2026-12-08: no Yocto change in a Mac or a Linux build, whose checkout it only dirtied; 2026-12-28, "wk build should
    not require changing the cwd": an agent in the person's own checkout, Zed's terminal in the container, builds there,
    and the patches would be the person's uncommitted changes). One that touches Tools/yocto alone (the Pi 5's 32-bit
    target) is read by the builds the cross-toolchain-helper runs, an image's and a cross build's (those with a target);
    one whose message says `For: pgo` on a line of its own (PLAN.md Patches: CMake's PGO flags, run-benchmark's end of an
    instrumented browser) by a profile-guided preset's builds, each phase's, and the collection between them. With no
    preset, every patch (the live check of each against upstream)."""
    names = sorted(n for n in os.listdir(PATCHES) if n.endswith(".patch")) if os.path.isdir(PATCHES) else []
    def read(name):
        with open(os.path.join(PATCHES, name), "rb") as f:
            return f.read()
    def yocto_alone(text):
        paths = re.findall(r"^diff --git a/(\S+) b/", text.decode(errors="replace"), re.M)
        return bool(paths) and all(path.startswith(YOCTO_TREE) for path in paths)
    def for_pgo(text):
        return re.search(rb"^For: pgo[ \t]*$", text.split(b"\n---\n", 1)[0], re.M) is not None
    kept = [(name, read(name)) for name in names]
    if preset is not None:
        kept = [(name, text) for name, text in kept
                if (target(preset) or not yocto_alone(text)) and (preset.pgo or not for_pgo(text))]
    return " ".join("%s:%s" % (name, hashlib.sha256(text).hexdigest()) for name, text in kept)


def same_patches(recorded, preset=None):
    """Whether a build's record of wk's patches (`record`'s third) is of wk's patches as they are for `preset`: each by
    name in order, and each applied one at its sha256; a skipped one (`<name>:skipped`, its Since commit not in the
    checkout) by name, since none of its text was built, and a checkout that came to contain the commit is another
    HEAD than the record's."""
    now, then = patches(preset).split(), recorded.split()
    return len(now) == len(then) and all(a == b or b == a.split(":")[0] + ":skipped" for a, b in zip(now, then))


def current(record, head, preset=None, config=None):
    """Whether a build's record (`record`'s) is of the commit `head` with wk's patches as they are for `preset`, and, where
    `config` is given, of that configuration: the products guard's judgement (wk.bench.guards.built), which a PGO phase
    reads of its own products before building (wk.bench.pgo)."""
    return record is not None and record[0] == head and same_patches(record[2], preset) and (config is None or record[3] == config)


def built(preset, out):
    """The file in a build's output directory that names the commit it was last built of, its preset and wk's patches."""
    return "%s/%s" % (output(preset, out), BUILT)


def configuration(preset, home, out):
    """What a build of `preset` is configured with, as one word: a hash of its argv (build_argv: the script, its flags, the
    CMake arguments, the environment) with the job count out of it. Recorded in `built` and read by a PGO chain before
    it resumes at a later phase (wk.bench.pgo): products built with other flags are not these (moose, 2026-12-16,
    TOOLING-ISSUES.md 22: a chain typed again after the cross build's flags were fixed would have collected on the
    uninstrumented build its record called current)."""
    return hashlib.sha256(" ".join(build_argv(preset, home, out, 0)).encode()).hexdigest()[:12]


def clangd_conf(preset, kind, out):
    """What `update-compile-commands-symlink.conf` in the checkout says for a build of `preset`: upstream's conf, read
    by its build (Tools/clangd/update-compile-commands-symlink) for the first candidate that exists, which becomes the
    checkout's `compile_commands.json`. The paths are the workspace's build directory's (`out`), whole: the build reads
    the conf in the SDK's mount namespace, where the checkout is /sdk/webkit and a path relative to it leads nowhere
    (moose, 2026-12-29: "None of the candidates ... exist"), and the build directory is at its own path there too. The
    preset being built first, then every CMake preset of this kind: clangd reads the preset built last."""
    first = [preset] + [p for p in PRESETS if kind in p.kinds and p.system == CMAKE and p.name != preset.name]
    seen, lines = set(), []
    for p in first:
        if p.products not in seen:
            seen.add(p.products)
            lines.append("    %s/%s/DeveloperTools/compile_commands.json" % (out, p.products))
    return ("# Written by `wk build %s`: the build points the checkout's compile_commands.json at the first of these that exists\n"
            "# (Tools/clangd/update-compile-commands-symlink), so clangd reads the preset built last.\n"
            "[update-compile-commands-symlink]\ncandidates =\n" % preset.name + "\n".join(lines) + "\n")


def recorded(preset, home, out, argv):
    """`argv`, a build run in the checkout after wk's patches are applied to it, and once it has succeeded the commit it
    built, the preset, its configuration and the patches in `built`: `<sha> <preset> <configuration> [<patch>:<sha256> ...]`,
    and for a cross build the SDK's version line after it (CROSS). A failed build leaves the last one's record, which is
    of the products still there."""
    if target(preset):
        return ["sh", "-c", CROSS, built(preset, out), preset.name, configuration(preset, home, out), target(preset), YOCTO_EXTRAS, PATCHES, patches(preset)] + list(argv)
    return ["sh", "-c", RECORD, built(preset, out), preset.name, configuration(preset, home, out), PATCHES, patches(preset)] + list(argv)


def record(text):
    """(the commit, the preset, the patches as `patches` says them, the configuration) a `built` file names on its first
    line, or None. A record from before configurations were written, and an image's, name none ("")."""
    words = (text or "").split("\n", 1)[0].split()
    if len(words) < 2:
        return None
    rest = words[2:]
    config = rest.pop(0) if rest and ":" not in rest[0] else ""
    return (words[0], words[1], " ".join(rest), config)


# An image's build (PLAN.md K21b-2), in the checkout. wk's patches are applied first, as for every build that reads them (APPLY): one
# of them is a target (patches/0002, the Pi 5's 32-bit userland). wk's image extras (lib/wk/bench/yocto/) are copied into
# Tools/yocto/image_extras/, upstream's place for them (untracked files there), each fragment's companions beside them
# (`wk-<fragment>.*`: a recipe, a script, a wic layout) and each one's sha256 appended to the fragment that names it:
# upstream's version hash reads the fragments' text alone, and the helper rebuilds nothing whose hash and images it
# already has. A cross build places them the same way first
# (PLACE), so its SDK is the image's, of the same hash. Then the helper's own two actions; the images it leaves in its
# workdir's build/image/ are copied to the preset's output, and `wk-built` is written: `<sha> <preset>`, upstream's
# version line (`<target> <hash>`, the workdir's .target-info-version, which the image carries as
# /usr/share/cross-target-info-version), then the files. The extras' directory is $x and the workdir $wd: APPLY reads the
# patches from $d and loops on $w.
PLACE = r"""x=Tools/yocto/image_extras
mkdir -p "$x" || exit
for f in "$from"/*.conf; do
    n=${f##*/}
    cp "$f" "$x/$n" || exit
    for r in "$from"/wk-"${n%.conf}".*; do
        [ -e "$r" ] || continue
        cp "$r" "$x/" && printf '# %s sha256 %s\n' "${r##*/}" "$(sha256sum < "$r" | cut -d' ' -f1)" >> "$x/$n" || exit
    done
done
"""
# Before the helper: the recipes whose tasks failed in the last bitbake run are cleaned, so the retry never reuses what
# a failed run left (moose, 2026-12-07: openjpeg's configure for the Pi 3 took zlib-native's libz.so for the target's
# while its sysroot was being extended, its compile failed, and a retry would skip the stamped configure and fail the
# same way; the same configure, run again, finds the target's). bitbake's console log names the failed tasks
# (`ERROR: Task (<recipe>.bb:do_<task>) failed`); the clean is the helper's own bitbake line (`_do_bitbake`: bash,
# oe-init-build-env on the build directory, the command) in the checkout's poky. Loud where it fails.
CLEAN = r"""log=$(ls -t "$wd"/build/tmp/log/cooker/*/console-latest.log 2>/dev/null | head -n 1)
failed=$([ -n "$log" ] && sed -n 's/^ERROR: Task (\(.*\)\.bb:do_[a-z_]*) failed with exit code.*/\1/p' "$log" | while IFS= read -r r; do
    n=${r##*/}; n=${n%%_*}; case $r in virtual:native:*) n=$n-native;; virtual:nativesdk:*) n=nativesdk-$n;; esac; echo "$n"; done | sort -u | tr '\n' ' ')
if [ -n "${failed% }" ]; then
    echo "==> cleans what failed in the last run: ${failed% }"
    b=$(cd "$wd/build" && pwd) || exit
    (cd "$wd/sources/poky" && bash -c ". oe-init-build-env \"$b\" > /dev/null && bitbake -c clean ${failed% }") || exit
fi
"""
IMAGE = r"""c=$(git rev-parse HEAD) || exit
out=$0 p=$1 t=$2 from=$3 d=$4 l=$5
wd=WebKitBuild/CrossToolChains/$t
""" + APPLY + PLACE + CLEAN + r"""for a in --build-toolchain --build-image; do
    Tools/Scripts/cross-toolchain-helper --cross-target="$t" $a || exit
done
rm -rf "$out" && mkdir -p "$out" && cp "$wd"/build/image/* "$out"/ || exit
for f in "$wd"/build/tmp/deploy/images/*/bootfiles/wk-*; do [ -e "$f" ] && { cp "$f" "$out"/ || exit; }; done
files=$(ls "$out") || exit
printf '%s %s%s\n%s\n%s\n' "$c" "$p" "${pr:+ $pr}" "$(cat "$wd/.target-info-version")" "$files" > "$out/wk-built"
"""
# A board's cross build (PLAN.md K21b-3): the extras placed as the image's were, then the build, then `wk-built`:
# `<sha> <preset>` and the version line of the SDK it was built in, which K21b-4's guard compares with the running
# image's. build-webkit builds the SDK itself when it is missing (webkitdirs.pm, determineArchitecture: the helper's
# --build-toolchain before anything else), with the extras the environment names.
CROSS = r"""c=$(git rev-parse HEAD) || exit
built=$0 p=$1 h=$2 t=$3 from=$4 d=$5 l=$6
shift 6
""" + APPLY + PLACE + r""""$@" || exit
v=$(cat "WebKitBuild/CrossToolChains/$t/.target-info-version") || exit
printf '%s %s %s%s\n%s\n' "$c" "$p" "$h" "${pr:+ $pr}" "$v" > "$built"
"""
# A Buildroot image's build (PLAN.md K21b-9), in the checkout, wk's patches applied first. The build host is a container
# of its own (lib/wk/bench/buildroot/Containerfile: Ubuntu 22.04 and the fork at its pin), made by the host's podman,
# which the workspace's container reaches as upstream's `podman-host`, the first time it is missing, tagged by the
# Containerfile's sha256: no setup step, and a changed pin is a new image. Not the setup's sdk role: that role pulls a
# published image and removes every other one no container uses, which this one is between builds, so it is made where
# it is used. In it, as Buildroot documents: `make <defconfig>` with wk's external tree, then `make wpewebkit-rebuild
# all` ("will rsync the source code from <pkg>_OVERRIDE_SRCDIR", its manual), the WebKit being the checkout through the
# package's WPEWEBKIT_OVERRIDE_SRCDIR in local.mk, jobs as BR2_JLEVEL (a kconfig symbol: make's command line, not the
# environment), the downloads and ccache in the wk home's cache by their environment variables, as the user (keep-id),
# the output directory $o under the workspace's build/. Then sdcard.img copied to the preset's output and `wk-built`:
# `<sha> <preset> [<patch>:<sha256> ...]`, the fork's commit and the defconfig, then the files.
BR_EXTERNAL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bench", "buildroot")
BR_MAKE = ('make -C /buildroot O="$0" BR2_EXTERNAL="$1" "$2" && make -C /buildroot O="$0" BR2_JLEVEL="$3" wpewebkit-rebuild all '
           '&& git -C /buildroot rev-parse HEAD > "$0/wk-fork"')
# The checkout's trees the WebKit build reads not, kept out of the package's copy; WebKitBuild holds the Yocto workdirs.
BR_EXCLUDE = " ".join("--exclude " + d for d in ("WebKitBuild", "LayoutTests", "JSTests", "PerformanceTests", "ManualTests", "Websites"))
BUILDROOT_IMAGE = r"""c=$(git rev-parse HEAD) || exit
out=$0 p=$1 cfg=$2 ext=$3 o=$4 cache=$5 j=$6 d=$7 l=$8
""" + APPLY + r"""tag=localhost/wk-buildroot:$(sha256sum < "$ext/Containerfile" | cut -c1-12) || exit
podman-host image exists "$tag" || podman-host build -t "$tag" -f "$ext/Containerfile" "$ext" || exit
mkdir -p "$o" "$cache/downloads" "$cache/ccache" || exit
printf 'WPEWEBKIT_OVERRIDE_SRCDIR = %s
WPEWEBKIT_OVERRIDE_SRCDIR_RSYNC_EXCLUSIONS = """ + BR_EXCLUDE + r"""
' "$PWD" > "$o/local.mk" || exit
podman-host run --rm --userns=keep-id -v "$PWD:$PWD:ro" -v "$ext:$ext:ro" -v "$o:$o" -v "$cache:$cache"     -e BR2_DL_DIR="$cache/downloads" -e BR2_CCACHE_DIR="$cache/ccache" "$tag" sh -c '""" + BR_MAKE + r"""' "$o" "$ext" "$cfg" "$j" || exit
rm -rf "$out" && mkdir -p "$out" && cp "$o/images/sdcard.img" "$out"/ || exit
files=$(ls "$out") || exit
printf '%s %s%s
%s %s
%s
' "$c" "$p" "${pr:+ $pr}" "$(cat "$o/wk-fork")" "$cfg" "$files" > "$out/wk-built"
"""
# No fragment for the profile runtime: upstream's SDK holds libclang_rt.profile-aarch64.a through compiler-rt-sanitizers-staticdev
# (the image installs compiler-rt-sanitizers; the SDK's staticdev packages follow), and a `profile` PACKAGECONFIG on
# compiler-rt made its staticdev ship the same file, which dnf refused in do_populate_sdk (moose, 2026-12-07 00:0x, both
# images at bitbake's last task: "file /usr/lib/clang/20.1.1/lib/linux/libclang_rt.profile-aarch64.a from install of
# compiler-rt-sanitizers-staticdev-20.1.1-r0 conflicts with file from package compiler-rt-staticdev-20.1.1-r0"); as the old
# tree found, the runtime comes with compiler-rt-sanitizers.
# The extras. The helper sorts them before it appends their fragments to local.conf (moose, 2026-12-08: "ab+bench+tailscale"
# then), so the order here is nothing; ab.conf's [all] line stands before bench.conf's unconditional config.txt lines. No
# tailscale since 2026-12-07 evening (the person): a board is on the LAN, reached as <name>.local by password.
EXTRAS = "bench+ab"
YOCTO_EXTRAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bench", "yocto")
CROSS_TARGET = "--cross-target="


def target(preset):
    """The target in Tools/yocto/targets.conf an image or a cross build is for, or None."""
    return next((f[len(CROSS_TARGET):] for f in preset.flags if f.startswith(CROSS_TARGET)), None)


def yocto_env(home, jobs):
    """What the helper is run with, by an image's build and by a cross build alike (one SDK of one hash for both): the
    extras by upstream's WEBKIT_CROSS_IMAGE_EXTRAS, which reaches the helper build-webkit runs too (the flag would not);
    the downloads and shared state in the wk home's cache, as upstream's README has a cache outside WebKitBuild (its
    workdir, WebKitBuild/CrossToolChains/<target>/, is fixed by the helper, and a change of the hash wipes it), shared by
    every workspace and target of the server, so a workspace that never built the image takes its SDK from there;
    bitbake's threads and make's jobs the sized count."""
    passed = ["DL_DIR=%s/cache/yocto/downloads" % home, "SSTATE_DIR=%s/cache/yocto/sstate" % home,
              "BB_NUMBER_THREADS=%d" % jobs, "PARALLEL_MAKE=-j %d" % jobs]
    return (["WEBKIT_CROSS_IMAGE_EXTRAS=" + EXTRAS] + passed
            + ["BB_ENV_PASSTHROUGH_ADDITIONS=" + " ".join(v.split("=")[0] for v in passed)])


def image_argv(preset, home, out, jobs):
    """An image's build, in the checkout."""
    if preset.system == BUILDROOT:
        return (["sh", "-c", BUILDROOT_IMAGE, output(preset, out), preset.name, preset.flags[0], BR_EXTERNAL,
                 "%s/buildroot/%s" % (out, preset.name), "%s/cache/buildroot" % home, str(jobs), PATCHES, patches(preset)])
    return (["env"] + yocto_env(home, jobs) + ["sh", "-c", IMAGE, output(preset, out), preset.name, target(preset), YOCTO_EXTRAS,
                                               PATCHES, patches(preset)])


# Upstream's CMake PGO ([CMake][GLIB] Support PGO features in regular CMake builds with clang, 2026-04-10; in 2.52 and
# not in 2.46). The person, 2026-12-06: "Do not apply pgo to 2.46, only to 2.52 onward": a checkout without it builds
# and measures the plain preset, the Mac's Xcode PGO too (a 2.46 tree predates the whole setup).
PGO_SINCE = "94556bd2d2ae842db20073afba23f52412dc6d81"
PGO_ARGV = ["git", "merge-base", "--is-ancestor", PGO_SINCE]


def plain(preset_name, kind):
    """The plain preset of a profile-guided one (wpe-release of wpe-release-pgo), or the preset itself."""
    return resolve(preset_name, kind).pgo or preset_name


def board_presets(board):
    """The presets `--on <board>` builds: WPE's, cross-compiled; the profile-guided one for a 64-bit board alone (the
    person, 2026-12-06, Q14: "PGO is only needed for 64-bit")."""
    return [p.name for p in PRESETS if "--wpe" in p.flags and (not p.pgo or wide(board))]


def wide(board):
    """Whether the board's userland is 64-bit (its conf's arch=, arm64 unless it says armhf)."""
    return board.get("arch", "arm64") == "arm64"


def for_board(preset):
    """Whether `preset` is built for a bench board alone: a port's PGO preset of CMake (wpe-release-pgo), whose collection
    runs on the board (PLAN.md K21b-7); natively no collection drives it."""
    return bool(preset.pgo) and preset.system == CMAKE and not preset.jsc_only


def cross(preset, board):
    """`preset` built for `board` (PLAN.md K21b-3): build-webkit's own --cross-target=<its image's target>, its products
    named as upstream names them (webkitdirs.pm, determinePassedConfiguration: `<configuration>_<target>`, so
    WPE/Release_rpi5-64bits-mesa), beside the native ones under the workspace's build/; a PGO preset's beside its plain
    preset's as natively (JSCOnly/Release, JSCOnly/Release-pgo): WPE/Release_rpi5-64bits-mesa-pgo."""
    t = target(resolve(board.get("image"), LINUX[0]))
    if for_board(preset) and not wide(board):
        die("%s is for a 64-bit board, and %s is %s: profile-guided builds are for 64-bit boards alone (the person, "
            "2026-12-06: \"PGO is only needed for 64-bit\"); `--on %s` builds %s"
            % (preset.name, board.name, board.get("arch"), board.name, ", ".join(board_presets(board))))
    if preset.name not in board_presets(board):
        die("%s is not built for a board: `--on %s` builds %s, cross-compiled on %s for its image's target, %s"
            % (preset.name, board.name, ", ".join(board_presets(board)), board.builder, t))
    products = re.sub(r"(-pgo)?$", lambda m: "_%s%s" % (t, m.group(1) or ""), preset.products, count=1)
    return dataclasses.replace(preset, flags=preset.flags + (CROSS_TARGET + t,), products=products)


def linux_ccache(out):
    """What ccache is told on Linux. CCACHE_DEPEND is what upstream's launcher sets on a Mac: a miss costs no second run
    of the preprocessor."""
    return ["CCACHE_DIR=%s/ccache" % out, "CCACHE_SLOPPINESS=" + SLOPPINESS, "CCACHE_NOHASHDIR=true", "CCACHE_DEPEND=true"]


def run_argv(preset, out, args, under=()):
    """The program `wk run` starts. `under` is the command that starts it in its place (`samply record ... --`), which
    is given the program's own words alone: a Mac hands the profiler nothing through a system program (`env`)."""
    built, under = products(preset, out), list(under)
    if not preset.jsc_only:
        return ["env", "WEBKIT_OUTPUTDIR=" + products(preset, out)] + under + ["Tools/Scripts/run-minibrowser"] + list(preset.flags) + list(args)
    if preset.kinds == MAC:
        return ["env", "DYLD_FRAMEWORK_PATH=" + built] + under + [built + "/jsc", "--validateOptions=1"] + list(args)
    return under + linux_jsc(built, args)


def linux_jsc(built, args):
    """The jsc of the Linux products `built` with `args`: in a workspace, and from a bench board's slot (K21b-6). Not
    run-jsc, which adds --useDollarVM=1 and hands jsc its arguments as one shell string. The products' lib/ goes before
    the SDK image's own LD_LIBRARY_PATH, which the build linked against, rather than replacing it."""
    return ["sh", "-c", 'export LD_LIBRARY_PATH="$0/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" && exec "$0/bin/jsc" "$@"', built,
            "--validateOptions=1"] + list(args)


def unsandbox(home):
    """On a Mac, the samply role's unsandbox-exec and the library it inserts, built beside the pinned samply."""
    where = os.path.dirname(samply_bin(home))
    return where + "/unsandbox-exec", where + "/libunsandbox.dylib"


def samply_bin(home):
    """The pinned samply, in the wk home's cache (the samply role). A Linux workspace's container holds the wk home at
    the server's own path, so it is the same program inside."""
    return "%s/cache/samply-%s/samply" % (home, VARS["wk_samply_version"])


def profile(out):
    """Where `wk samply` has samply save a workspace's profile, under its build directory: one file, replaced by the
    next. `syms` is what samply resolved of its frames, written beside it by samply's own naming."""
    return out + "/profile.json.gz"


def syms(out):
    return out + "/profile.json.syms.json"


def mac_app_env(built):
    """What run-minibrowser's webkitdirs.pm (setupMacWebKitEnvironment) sets before it starts a Mac app of the products
    `built`: the frameworks' paths, each with the `__XPC_` copy XPC strips the prefix from and hands the app's XPC
    services (the web processes), and the word that has WebKit leave the framework path alone."""
    return ["DYLD_FRAMEWORK_PATH=" + built, "__XPC_DYLD_FRAMEWORK_PATH=" + built, "DYLD_LIBRARY_PATH=" + built,
            "__XPC_DYLD_LIBRARY_PATH=" + built, "WEBKIT_UNSET_DYLD_FRAMEWORK_PATH=YES"]


def record_argv(preset, home, out, args):
    """`run_argv` started by `samply record`, which saves the profile when the program ends and serves nothing."""
    # The profile holds addresses, and samply writes what it resolved of every frame beside it: an agent reads the two
    # with no browser, and `samply load` answers the profiler from the second. On Linux nothing else could: the program
    # runs in the workspace's container and the profile is served outside it, where the image's libraries are not
    # (measured on ante with the SDK's image: the container's libc resolved with it and not without). The flag is
    # samply's own word for it at the pinned version.
    samply = [samply_bin(home), "record", "--save-only", "--unstable-presymbolicate", "--output", profile(out), "--"]
    if preset.kinds == MAC and not preset.jsc_only:
        # Measured on tolken (macOS 27.2.1, samply 0.13.1): `samply record -- /usr/bin/env <program>` and
        # `-- /bin/sh -c 'exec <program>'` both end "Could not obtain the root task". samply is handed a process's task
        # port by a library it has dyld insert, and macOS strips that from a system program's environment: so not
        # run-minibrowser, a script of the system's perl, but the app's own binary, with the environment the script
        # would have set (and none of its flags, which are build-webkit's). samply sets its own two variables with
        # `__XPC_` copies too (its src/mac/process_launcher.rs), so the web processes, XPC services of the app, are in
        # the profile. The app's own process is sandboxed (its entitlements) and its registration was denied, so it was
        # missing (tolken, 2026-12-08): it is started through the samply role's unsandbox-exec, which inserts the
        # role's library that skips the sandbox's entry in the app alone (ansible/roles/samply/files/unsandbox.c).
        built = products(preset, out)
        exec_, library = unsandbox(home)
        return ["env"] + mac_app_env(built) + samply + [exec_, library, built + "/MiniBrowser.app/Contents/MacOS/MiniBrowser"] + list(args)
    return run_argv(preset, out, args, samply)


def serve_argv(home, out, address):
    """samply serving the saved profile on `address` until it is interrupted. It prints the profiler's URL itself,
    which names the address for the profile and for its symbols."""
    return [samply_bin(home), "load", "--no-open", "--address", address, profile(out)]


def paths(args):
    return [a for a in args if not a.startswith("-")]


def jsc_test_names(path):
    """The names run-jsc-stress-tests gives a test at `path` (under JSTests/, with or without that prefix), which its
    --filter is matched against: `<collection>/<test>`, the collection being the directory's name for JSTests/stress
    and a yaml's file name for the others, whose tests keep their path under JSTests/ (wasm.yaml/wasm/x.js,
    microbenchmarks.yaml/microbenchmarks/x.js; simplifyCollectionName and baseOutputName in the script), and
    JSTests/mozilla's mozilla-tests.yaml. The path as typed is among them, for a name typed in that form already
    (tolken, 2026-12-10, extra-tooling-issues.md 3: 1,200 names typed as paths, and the 86 under stress ran)."""
    rel = path[len("JSTests/"):] if path.startswith("JSTests/") else path
    first, _, rest = rel.partition("/")
    names = [rel]
    if first == "stress":
        pass
    elif first == "mozilla" and rest:
        names.append("mozilla-tests.yaml/" + rest)
    elif rest and not first.endswith(".yaml"):
        names.append("%s.yaml/%s" % (first, rel))
    return names


def test_argv(preset, home, out, jobs, args):
    env = ["env", "WEBKIT_OUTPUTDIR=" + products(preset, out)]
    options = [a for a in args if a.startswith("-")]
    if preset.jsc_only:
        # run-javascriptcore-tests takes no path: a bare word is ignored, so the tests named become its filter. A filter
        # reaches the stress and Mozilla collections alone: the test programs (testmasm, testair, testb3, testdfg, testapi
        # and those after them) would still run first, so with tests named the two collections are asked for by name,
        # which is how the script is told to run nothing else.
        named = [re.escape(name) for p in paths(args) for name in jsc_test_names(p)]
        script = ["Tools/Scripts/run-javascriptcore-tests"] + list(preset.flags)
        running = ["--no-fail-fast", "--child-processes=%d" % jobs]
        if not named:
            # The whole suite needs the test programs, which `wk build` does not build: jsc-all is upstream's target for
            # jsc and them (build-jsc's), built here by CMake in the tree `wk build` configured, with the build's ccache
            # (and on a Mac its PATH). Not by the script: its build-jsc has other arguments than build-webkit's, so it
            # would configure the tree again without wk's; and it takes no --cmake or --makeargs (tolken, 2026-12-10,
            # extra-tooling-issues.md 2: "Unrecognized option", exit 2, for both).
            build = ["env", mac_path(home), "CCACHE_DIR=%s/ccache" % out] if preset.kinds == MAC else ["env"] + linux_ccache(out)
            return (build + ["sh", "-c", 'cmake --build "$0" --target jsc-all -j%d && exec "$@"' % jobs, products(preset, out)]
                    + env + script + ["--no-build"] + running + options)
        return (env + script + ["--no-build"] + running
                + ["--jsc-stress", "--mozilla-tests", "--filter", "^(%s)(\\..*)?$" % "|".join(named)] + options)
    return (env + (SOFTWARE_GL if preset.system == CMAKE else []) + ["Tools/Scripts/run-webkit-tests"] + list(preset.flags)
            + ["--no-build", "--no-retry-failures", "--child-processes=%d" % jobs] + list(args))


def missing_argv(src, tests, under="LayoutTests"):
    """Prints each of `tests` (its ?query aside) that is under neither `under`/ (LayoutTests, or JSTests for a jsc
    preset's) nor the checkout."""
    return ["sh", "-c", 'for t in "$@"; do p=${t%%\\?*}; [ -e "$0/$1/$p" ] || [ -e "$0/$p" ] || printf "%s\\n" "$t"; done',
            src, under] + list(tests)


# git-webkit's own setup of a checkout: WebKit's git configuration and hooks, and the person's fork verified with
# their GitHub login. --defaults asks nothing; it marks the checkout webkitscmpy.setup = true when it succeeds. --merge
# turns rebasing off (the person, 2026-12-04): it sets pull.rebase false, which `git pull` and `git-webkit pr` (with
# no webkitscmpy.auto-rebase-branch, which --merge leaves unset) both read, in place of WebKit's project default of true.
# It runs under the system's python3, as a task does: a login's newer one (Homebrew's 3.15 on tolken) finds no
# MarkupSafe archive for its jinja2 and the hooks are not installed (measured, 2026-11-29). On a checkout that is not
# on main (a workspace's branch, an A/B arm's detached commit) the setup asks "Would you like to continue setup?", which
# --defaults does not answer: read from /dev/null it died of EOFError on every `wk enter` of such a workspace, never
# marking the checkout set up, so it ran again each time (moose, 2026-12-15, TOOLING-ISSUES.md 4 and 8). Its stdin is
# the one answer; its stdout goes to stderr, so `wk enter <ws> -- <command>` prints the command's output and nothing else.
SETUP_ARGV = ["sh", "-c", 'PATH=/usr/bin:/bin:/usr/sbin:/sbin:"$PATH"; printf "Yes\\n" | Tools/Scripts/git-webkit setup --defaults --merge 1>&2']
SET_UP = re.compile(r"^\[webkitscmpy\][^\[]*^\s*setup\s*=\s*true\s*$", re.M)


def set_up(git_config):
    """Whether a checkout's .git/config says git-webkit has set it up."""
    return bool(git_config and SET_UP.search(git_config))
