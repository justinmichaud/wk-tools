import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from wk import webkit
from wk.core.errors import Refused

HOME, OUT = "/h/wk", "/w/x/build"
RELEASE = ('-DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_C_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG" '
           '-DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG" -DDEBUG_FISSION=ON')
FAST = "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + webkit.FAST_BUILD
COMMON = "-DDEVELOPER_MODE=ON -DUSE_VULKAN=OFF -DENABLE_THUNDER=OFF -DCMAKE_Swift_NUM_THREADS=1 -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DCLANGD_AUTO_SETUP=ON"
JSC_TARGETS = "--makeargs=jsc UpdateClangdConf UpdateCompileCommandsSymlink"     # upstream's clangd setup's targets beside jsc
MAC_SCRIPT = ('test -e "$0/build.ninja" && grep -qx "CLANGD_AUTO_SETUP:BOOL=ON" "$0/CMakeCache.txt" || cmake -B "$0" "$@" || exit; '
              'exec cmake --build "$0" --target jsc --target UpdateClangdConf --target UpdateCompileCommandsSymlink -j%d')
CCACHE = ["CC=clang", "CXX=clang++", "WEBKIT_OUTPUTDIR=/w/x/build/JSCOnly/Release", "CCACHE_DIR=/w/x/build/ccache",
          "CCACHE_SLOPPINESS=pch_defines,time_macros,include_file_mtime,include_file_ctime", "CCACHE_NOHASHDIR=true", "CCACHE_DEPEND=true"]


class TestPresets(unittest.TestCase):
    def test_the_names_and_which_kind_of_machine_builds_each(self):
        self.assertEqual(webkit.names(), ["jsc-debug", "jsc-release", "gtk-debug", "gtk-release", "wpe-release", "mac-debug", "mac-release",
                                          "jsc-release-pgo", "mac-release-pgo", "wpe-release-pgo", "image-rpi5-64", "image-rpi4-64", "image-rpi4-32", "image-rpi3-32", "image-rpi5-32", "image-rpi3-32-buildroot", "image-rpi4-32-buildroot"])
        self.assertEqual((webkit.names("linux"), webkit.names("mac")),
                         (["jsc-debug", "jsc-release", "gtk-debug", "gtk-release", "wpe-release", "jsc-release-pgo", "wpe-release-pgo",
                           "image-rpi5-64", "image-rpi4-64", "image-rpi4-32", "image-rpi3-32", "image-rpi5-32", "image-rpi3-32-buildroot", "image-rpi4-32-buildroot"],
                          ["jsc-debug", "jsc-release", "mac-debug", "mac-release", "jsc-release-pgo", "mac-release-pgo"]))

    def test_the_memory_of_a_job_is_by_build_system_and_port(self):
        self.assertEqual([webkit.resolve(name, kind).mb_per_job for name, kind in (("jsc-release", "linux"), ("gtk-debug", "linux"),
                                                                                  ("jsc-release", "mac"), ("mac-debug", "mac"))],
                         [1536, 4608, 1536, 3072])

    def test_an_unknown_preset_is_refused_listing_the_names(self):
        self.assertRaisesRegex(Refused, "no preset named jsc-fast: the presets are jsc-debug, jsc-release, gtk-debug, gtk-release, "
                                        "wpe-release, mac-debug, mac-release", webkit.resolve, "jsc-fast", "linux")

    def test_a_preset_this_kind_of_machine_cannot_build_is_refused_naming_those_it_can(self):
        self.assertRaisesRegex(Refused, "mac-release builds on a mac server, and this one is linux: the presets that build here are "
                                        "jsc-debug, jsc-release, gtk-debug, gtk-release, wpe-release, jsc-release-pgo", webkit.resolve, "mac-release", "linux")
        self.assertRaisesRegex(Refused, "gtk-debug builds on a linux server, and this one is mac: the presets that build here are "
                                        "jsc-debug, jsc-release, mac-debug, mac-release, jsc-release-pgo, mac-release-pgo", webkit.resolve, "gtk-debug", "mac")


class TestBuild(unittest.TestCase):
    def build(self, name, kind, jobs=8):
        return webkit.build_argv(webkit.resolve(name, kind), HOME, OUT, jobs)

    def test_a_cmake_jsc_build(self):
        self.assertEqual(self.build("jsc-release", "linux"),
                         ["env"] + CCACHE + ["NUMBER_OF_PROCESSORS=8", "WEBKIT_NINJA_LINK_MAX=1",
                                             "Tools/Scripts/build-webkit", "--no-fatal-warnings", "--use-ccache", "--jsc-only", "--release",
                                             "--cmakeargs=%s %s %s" % (COMMON, RELEASE, FAST), JSC_TARGETS])

    def test_a_debug_build_pins_no_optimisation(self):
        self.assertEqual(self.build("jsc-debug", "linux")[-4:], ["--jsc-only", "--debug", "--cmakeargs=%s %s" % (COMMON, FAST), JSC_TARGETS])
        self.assertEqual(self.build("gtk-debug", "linux")[-3:], ["--gtk", "--debug", "--cmakeargs=" + COMMON])

    def test_the_job_count_is_in_the_environment_alone_so_that_another_count_is_the_same_arguments_to_the_script(self):
        # build-webkit configures again when its arguments differ from the last build's, and takes -j from NUMBER_OF_PROCESSORS.
        for name in [n for n in webkit.names("linux") if webkit.resolve(n, "linux").system not in webkit.IMAGES]:
            eight, nine = self.build(name, "linux", 8), self.build(name, "linux", 9)
            self.assertEqual([(a, b) for a, b in zip(eight, nine) if a != b], [("NUMBER_OF_PROCESSORS=8", "NUMBER_OF_PROCESSORS=9")], name)
            self.assertNotIn("-j", " ".join(eight[eight.index("Tools/Scripts/build-webkit"):]).replace("--jsc-only", ""), name)

    def test_a_full_port_does_not_ask_webkit_for_ccache(self):
        argv = self.build("wpe-release", "linux", 3)
        self.assertEqual(argv[8:], ["NUMBER_OF_PROCESSORS=3", "WEBKIT_NINJA_LINK_MAX=1", "Tools/Scripts/build-webkit",
                                    "--no-fatal-warnings", "--wpe", "--release",
                                    "--cmakeargs=%s %s -DENABLE_WPE_PLATFORM=ON" % (COMMON, RELEASE)])
        self.assertEqual(self.build("gtk-release", "linux")[-1], "--cmakeargs=%s %s" % (COMMON, RELEASE))

    def test_xcode_is_told_its_jobs(self):
        self.assertEqual(self.build("mac-release", "mac", 6), ["env", "WEBKIT_OUTPUTDIR=/w/x/build/Release", "Tools/Scripts/build-webkit", "--release", "-jobs", "6"])

    def test_a_macs_jsc_build_finds_the_pinned_cmake_ninja_and_ccache_after_the_systems_own_and_nothing_of_homebrews(self):
        self.assertEqual(webkit.mac_path("/h/wk"), "PATH=/usr/bin:/bin:/usr/sbin:/sbin:/h/wk/cache/cmake-4.1.6/CMake.app/Contents/bin:"
                                                   "/h/wk/cache/ninja-1.13.2:/h/wk/cache/ccache-4.12.3")
        self.assertEqual(self.build("jsc-debug", "mac", 6)[1], webkit.mac_path(HOME))

    def test_a_macs_jsc_is_cmake_by_upstreams_preset_with_wks_file_included_building_jsc_alone(self):
        included = os.path.join(os.path.dirname(os.path.abspath(webkit.__file__)), "webkit-fast-build.cmake")
        for name, upstream, built in (("jsc-debug", "mac-dev-debug", "Debug"), ("jsc-release", "mac-dev-release", "Release")):
            self.assertEqual(self.build(name, "mac", 6),
                             ["env", webkit.mac_path(HOME), "CCACHE_DIR=/w/x/build/ccache", "sh", "-c",
                              MAC_SCRIPT % 6,
                              "/w/x/build/cmake-mac/" + built, "--preset", upstream, "-DCLANGD_AUTO_SETUP=ON", "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + included])
        self.assertTrue(os.path.isfile(included))

    def test_a_macs_jsc_is_configured_once_then_built_and_a_configure_that_fails_is_the_builds_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, calls = tmp + "/build", tmp + "/calls"
            with open(tmp + "/cmake", "w") as f:     # configures by writing build.ninja and the cache, unless told to fail
                f.write('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n[ "$1" = --build ] && exit 0\n[ -n "$FAIL" ] && exit 7\n'
                        'mkdir -p "$2" && touch "$2/build.ninja" && echo "CLANGD_AUTO_SETUP:BOOL=ON" > "$2/CMakeCache.txt"\n')
            os.chmod(tmp + "/cmake", 0o755)
            argv = webkit.build_argv(webkit.resolve("jsc-debug", "mac"), HOME, out, 6)[3:]     # after env and its two settings
            configure = "-B %s/cmake-mac/Debug --preset mac-dev-debug -DCLANGD_AUTO_SETUP=ON -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=%s" % (out, webkit.FAST_BUILD)
            build = "--build %s/cmake-mac/Debug --target jsc --target UpdateClangdConf --target UpdateCompileCommandsSymlink -j6" % out
            env = {"PATH": tmp + ":" + os.environ["PATH"], "CALLS": calls}
            self.assertEqual(subprocess.run(argv, env=dict(env, FAIL="1")).returncode, 7)
            self.assertEqual(subprocess.run(argv, env=env).returncode, 0)
            self.assertEqual(subprocess.run(argv, env=env).returncode, 0)
            with open(calls) as f:
                self.assertEqual(f.read().splitlines(), [configure, configure, build, build])

    def test_the_included_file_is_in_linuxs_jsc_builds_alone(self):
        for name in webkit.names("linux"):
            self.assertEqual("webkit-fast-build" in " ".join(self.build(name, "linux")), name.startswith("jsc-"), name)


# A tree shaped as WebKit's is where the included file acts: WTF an object library, JavaScriptCore a shared library that
# links it and the LowLevelInterpreterLib object library, a generated table among JavaScriptCore's sources, and the
# offlineasm header among LowLevelInterpreterLib's.
TOY = {
    "CMakeLists.txt": 'cmake_minimum_required(VERSION 3.24)\nproject(Toy C)\n'
                      'set(JAVASCRIPTCORE_DIR "${CMAKE_SOURCE_DIR}/Source/JavaScriptCore")\n'
                      'add_subdirectory(Source/WTF)\nadd_subdirectory(Source/JavaScriptCore)\n',
    "Source/WTF/CMakeLists.txt": 'add_library(WTF OBJECT wtf.c)\n',
    "Source/WTF/wtf.c": 'int wtf(void) { return 40; }\n',
    "Source/JavaScriptCore/CMakeLists.txt":
        'add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/Table.lut.h" DEPENDS "${JAVASCRIPTCORE_DIR}/table.in"\n'
        '    COMMAND ${CMAKE_COMMAND} -E copy "${JAVASCRIPTCORE_DIR}/table.in" "${CMAKE_CURRENT_BINARY_DIR}/Table.lut.h")\n'
        'add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/LLIntAssembly.h" DEPENDS "${JAVASCRIPTCORE_DIR}/llint.in"\n'
        '    COMMAND ${CMAKE_COMMAND} -E copy "${JAVASCRIPTCORE_DIR}/llint.in" "${CMAKE_CURRENT_BINARY_DIR}/LLIntAssembly.h")\n'
        'add_library(LowLevelInterpreterLib OBJECT llint.c "${CMAKE_CURRENT_BINARY_DIR}/LLIntAssembly.h")\n'
        'target_include_directories(LowLevelInterpreterLib PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")\n'
        'add_library(JavaScriptCore SHARED jsc.c "${CMAKE_CURRENT_BINARY_DIR}/Table.lut.h")\n'
        'target_include_directories(JavaScriptCore PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")\n'
        'target_link_libraries(JavaScriptCore PRIVATE WTF LowLevelInterpreterLib)\n'
        'target_link_options(JavaScriptCore PRIVATE -Wl,-z,defs)\n',
    "Source/JavaScriptCore/table.in": '#define TABLE 1\n',
    "Source/JavaScriptCore/llint.in": '#define LLINT 1\n',
    "Source/JavaScriptCore/llint.c": '#include "LLIntAssembly.h"\nint llint(void) { return LLINT; }\n',
    "Source/JavaScriptCore/jsc.c": '#include "Table.lut.h"\nint wtf(void);\nint llint(void);\nint jsc(void) { return wtf() + llint() + TABLE; }\n',
}


@unittest.skipUnless(sys.platform == "linux" and shutil.which("cmake") and shutil.which("ninja") and shutil.which("cc"),
                     "needs Linux, cmake, ninja and a C compiler")
class TestTheIncludedFile(unittest.TestCase):
    """CMake itself, on a tree shaped as WebKit's: what Ninja is told to wait for, with the file and without."""

    def configured(self, tmp, name, *args):
        for path, text in TOY.items():
            os.makedirs(os.path.dirname(os.path.join(tmp, "src", path)), exist_ok=True)
            with open(os.path.join(tmp, "src", path), "w") as f:
                f.write(text)
        done = subprocess.run(["cmake", "-G", "Ninja", "-S", tmp + "/src", "-B", tmp + "/" + name] + list(args),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        with open(os.path.join(tmp, name, "build.ninja")) as f:
            return done.stdout, f.read()

    def statement(self, ninja, output):
        return re.search(r"^build [^\n]*%s[^\n]*$" % re.escape(output), ninja, re.M).group(0)

    def test_generated_sources_wait_for_no_wtf_object_and_compiles_for_no_offlineasm_header_and_the_library_still_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            said, stock = self.configured(tmp, "stock")
            self.assertNotIn("wk-fast-build", said)
            self.assertIn("Source/WTF/WTF", self.statement(stock, "Table.lut.h |").split("||")[1])
            self.assertRegex(self.statement(stock, "cmake_object_order_depends_target_JavaScriptCore:"), "LLIntAssembly.h|_LowLevelInterpreterLib")
            said, fast = self.configured(tmp, "fast", FAST)
            self.assertIn("wk-fast-build: JavaScriptCore's generated sources no longer wait for WTF's objects", said)
            self.assertIn("wk-fast-build: JavaScriptCore compiles no longer wait for LLIntAssembly.h", said)
            self.assertNotIn("Source/WTF/WTF", (self.statement(fast, "Table.lut.h |").split("||") + [""])[1])
            self.assertNotRegex(self.statement(fast, "cmake_object_order_depends_target_JavaScriptCore:"), "LLIntAssembly.h|_LowLevelInterpreterLib")
            # The library is the same link: WTF's objects and the interpreter's object in it, nothing undefined, and
            # an edit to either generator's input relinks it.
            link = self.statement(fast, "libJavaScriptCore.so:")
            self.assertIn("Source/WTF/CMakeFiles/WTF.dir/wtf.c.o", link)
            built = subprocess.run(["ninja", "-C", tmp + "/fast", "-v"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            self.assertEqual(built.returncode, 0, built.stdout)
            self.assertRegex(built.stdout, r"LowLevelInterpreterLib\.dir/\S*llint\.c\.o .*-shared .*-o \S*libJavaScriptCore\.so")
            again = subprocess.run(["ninja", "-C", tmp + "/fast"], stdout=subprocess.PIPE, text=True)
            self.assertIn("no work to do", again.stdout)
            for edited in ("llint.in", "table.in"):
                with open(tmp + "/src/Source/JavaScriptCore/" + edited, "a") as f:
                    f.write("/* edited */\n")
                rebuilt = subprocess.run(["ninja", "-C", tmp + "/fast", "-v"], stdout=subprocess.PIPE, text=True)
                self.assertEqual(rebuilt.returncode, 0, rebuilt.stdout)
                self.assertIn("libJavaScriptCore.so", rebuilt.stdout, edited)


class TestRun(unittest.TestCase):
    def test_a_jsc_preset_runs_the_built_jsc_against_its_own_libraries_validating_options(self):
        self.assertEqual(webkit.run_argv(webkit.resolve("jsc-debug", "linux"), OUT, ["-e", "1"]),
                         ["sh", "-c", 'export LD_LIBRARY_PATH="$0/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" && exec "$0/bin/jsc" "$@"',
                          "/w/x/build/JSCOnly/Debug", "--validateOptions=1", "-e", "1"])
        self.assertEqual(webkit.run_argv(webkit.resolve("jsc-release", "mac"), OUT, ["-e", "1"]),
                         ["env", "DYLD_FRAMEWORK_PATH=/w/x/build/cmake-mac/Release", "/w/x/build/cmake-mac/Release/jsc", "--validateOptions=1", "-e", "1"])

    def test_the_built_lib_goes_before_the_images_own_and_jsc_gets_its_arguments_and_gives_its_status(self):
        with tempfile.TemporaryDirectory() as out:
            built = out + "/JSCOnly/Release"
            os.makedirs(built + "/bin")
            with open(built + "/bin/jsc", "w") as f:
                f.write('#!/bin/sh\nprintf "%s\\n" "$LD_LIBRARY_PATH" "$@"\nexit 3\n')
            os.chmod(built + "/bin/jsc", 0o755)
            argv = webkit.run_argv(webkit.resolve("jsc-release", "linux"), out, ["-e", "print('a b')", "x.js"])
            for image, path in (({"LD_LIBRARY_PATH": "/jhbuild/install/lib"}, built + "/lib:/jhbuild/install/lib"), ({}, built + "/lib")):
                r = subprocess.run(argv, env=dict(image, PATH=os.environ["PATH"]), stdout=subprocess.PIPE, universal_newlines=True)
                self.assertEqual((r.returncode, r.stdout), (3, "%s\n--validateOptions=1\n-e\nprint('a b')\nx.js\n" % path))

    def test_a_full_port_runs_its_browser_launcher(self):
        self.assertEqual(webkit.run_argv(webkit.resolve("gtk-release", "linux"), OUT, ["https://example.org"]),
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/GTK/Release", "Tools/Scripts/run-minibrowser", "--gtk", "--release", "https://example.org"])


class TestSetup(unittest.TestCase):
    def test_the_setup_is_answered_yes_on_a_branch_and_prints_on_stderr_alone(self):
        # A fake git-webkit that asks as the real one does on a checkout that is not on main (setup.py, Terminal.choose):
        # it reads its answer from stdin, which /dev/null refused (EOFError, moose 2026-12-15), and prints its progress.
        with tempfile.TemporaryDirectory() as src:
            os.makedirs(src + "/Tools/Scripts")
            with open(src + "/Tools/Scripts/git-webkit", "w") as f:
                f.write('#!/bin/sh\nprintf "%s\\n" "$@"\nread -r a || { echo EOF; exit 255; }\n[ "$a" = Yes ] || exit 3\necho "Setup succeeded!"\n')
            os.chmod(src + "/Tools/Scripts/git-webkit", 0o755)
            r = subprocess.run(webkit.SETUP_ARGV, cwd=src, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", "setup\n--defaults\n--merge\nSetup succeeded!\n"))


class TestTest(unittest.TestCase):
    def test_jsc_tests_take_no_path_so_the_tests_named_become_one_filter_and_only_then_are_the_test_programs_skipped(self):
        head = ["env", "WEBKIT_OUTPUTDIR=/w/x/build/JSCOnly/Release", "Tools/Scripts/run-javascriptcore-tests", "--jsc-only", "--release", "--no-build",
                "--no-fail-fast", "--child-processes=4"]
        preset = webkit.resolve("jsc-release", "linux")
        self.assertEqual(webkit.test_argv(preset, HOME, OUT, 4, ["JSTests/stress/a.js", "--quick", "wasm.yaml/x"]),
                         head + ["--jsc-stress", "--mozilla-tests", "--filter", r"^(stress/a\.js|wasm\.yaml/x)(\..*)?$", "--quick"])
        # A test outside stress is named by its path and by its collection's name (tolken, 2026-12-10: 1,200 names, the
        # 86 under stress ran): wasm.yaml/wasm/x.js, microbenchmarks.yaml/microbenchmarks/x.js, mozilla-tests.yaml/ecma/x.js.
        self.assertEqual(webkit.test_argv(preset, HOME, OUT, 4, ["JSTests/wasm/stress/x.js", "microbenchmarks/m.js", "JSTests/mozilla/ecma/e.js"])[-2:],
                         ["--filter", r"^(wasm/stress/x\.js|wasm\.yaml/wasm/stress/x\.js|microbenchmarks/m\.js|microbenchmarks\.yaml/microbenchmarks/m\.js"
                                      r"|mozilla/ecma/e\.js|mozilla\-tests\.yaml/ecma/e\.js)(\..*)?$"])
        # The whole suite starts with the test programs, which `wk build` does not build: CMake builds upstream's
        # target for them first, in the build's tree and with its ccache, and the script is still told not to build.
        whole = ["env"] + CCACHE[3:] + ["sh", "-c", 'cmake --build "$0" --target jsc-all -j4 && exec "$@"', "/w/x/build/JSCOnly/Release"] + head
        self.assertEqual(webkit.test_argv(preset, HOME, OUT, 4, []), whole)
        self.assertEqual(webkit.test_argv(preset, HOME, OUT, 4, ["--memory-limited"]), whole + ["--memory-limited"])

    def test_linuxs_whole_jsc_suite_runs_once_the_test_programs_are_built_and_a_build_that_fails_is_its_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(tmp + "/src/Tools/Scripts")
            for path, body in ((tmp + "/cmake", '[ -n "$FAIL" ] && exit 7\nexit 0\n'), (tmp + "/src/Tools/Scripts/run-javascriptcore-tests", 'exit 3\n')):
                with open(path, "w") as f:
                    f.write('#!/bin/sh\nprintf "%s|%s|%s\\n" "${0##*/}" "$*" "${CCACHE_DIR-} ${WEBKIT_OUTPUTDIR-}" >> "$CALLS"\n' + body)
                os.chmod(path, 0o755)
            argv = webkit.test_argv(webkit.resolve("jsc-debug", "linux"), HOME, tmp + "/build", 6, ["--quick"])
            env = {"PATH": tmp + ":" + os.environ["PATH"], "CALLS": tmp + "/calls"}
            self.assertEqual(subprocess.run(argv, env=dict(env, FAIL="1"), cwd=tmp + "/src").returncode, 7)
            self.assertEqual(subprocess.run(argv, env=env, cwd=tmp + "/src").returncode, 3)
            built = "cmake|--build %s/build/JSCOnly/Debug --target jsc-all -j6|%s/build/ccache " % (tmp, tmp)
            with open(tmp + "/calls") as f:
                self.assertEqual(f.read().splitlines(),
                                 [built, built, "run-javascriptcore-tests|--jsc-only --debug --no-build --no-fail-fast --child-processes=6 --quick|"
                                                "%s/build/ccache %s/build/JSCOnly/Debug" % (tmp, tmp)])

    def test_layout_tests_render_in_software_on_a_cmake_port_and_take_their_words_as_they_are(self):
        self.assertEqual(webkit.test_argv(webkit.resolve("wpe-release", "linux"), HOME, OUT, 2, ["fast/dom", "--verbose"]),
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/WPE/Release", "LIBGL_ALWAYS_SOFTWARE=1", "GALLIUM_DRIVER=llvmpipe", "WEBKIT_DISABLE_DMABUF_RENDERER=1",
                          "Tools/Scripts/run-webkit-tests", "--wpe", "--release", "--no-build", "--no-retry-failures", "--child-processes=2",
                          "fast/dom", "--verbose"])
        self.assertEqual(webkit.test_argv(webkit.resolve("mac-debug", "mac"), HOME, OUT, 2, [])[:4],
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/Debug/Debug", "Tools/Scripts/run-webkit-tests", "--debug"])

    def test_xcode_builds_a_configurations_products_under_the_builds_outputdir_and_the_scripts_are_given_that(self):
        preset = webkit.resolve("mac-release", "mac")
        self.assertEqual(webkit.build_argv(preset, HOME, OUT, 6)[1], "WEBKIT_OUTPUTDIR=/w/x/build/Release")
        self.assertEqual(webkit.test_argv(preset, HOME, OUT, 2, [])[:3],
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/Release/Release", "Tools/Scripts/run-webkit-tests"])

    def test_a_macs_named_jsc_tests_need_jsc_alone_and_its_whole_suite_has_upstreams_script_build_the_test_programs_sized(self):
        self.assertEqual(webkit.test_argv(webkit.resolve("jsc-debug", "mac"), HOME, OUT, 10, ["JSTests/stress/a.js"]),
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/cmake-mac/Debug", "Tools/Scripts/run-javascriptcore-tests", "--debug", "--no-build",
                          "--no-fail-fast", "--child-processes=10", "--jsc-stress", "--mozilla-tests", "--filter", r"^(stress/a\.js)(\..*)?$"])
        # The whole suite's test programs built by CMake in the build's tree, as on Linux: the script takes no --cmake or
        # --makeargs (tolken, 2026-12-10, extra-tooling-issues.md 2: "Unrecognized option", exit 2).
        for name, flag, built in (("jsc-debug", "--debug", "Debug"), ("jsc-release", "--release", "Release")):
            self.assertEqual(webkit.test_argv(webkit.resolve(name, "mac"), HOME, OUT, 10, ["--memory-limited"]),
                             ["env", webkit.mac_path(HOME), "CCACHE_DIR=/w/x/build/ccache", "sh", "-c",
                              'cmake --build "$0" --target jsc-all -j10 && exec "$@"', "/w/x/build/cmake-mac/" + built,
                              "env", "WEBKIT_OUTPUTDIR=/w/x/build/cmake-mac/" + built, "Tools/Scripts/run-javascriptcore-tests", flag, "--no-build",
                              "--no-fail-fast", "--child-processes=10", "--memory-limited"])

    def test_the_words_that_name_tests_are_those_that_are_not_options(self):
        self.assertEqual(webkit.paths(["fast/dom", "--verbose", "a.html?q=1"]), ["fast/dom", "a.html?q=1"])

    def test_the_existence_check_prints_the_tests_that_are_nowhere(self):
        with tempfile.TemporaryDirectory() as src:
            os.makedirs(src + "/LayoutTests/fast")
            for path in ("/LayoutTests/fast/a.html", "/b.html"):
                open(src + path, "w").close()
            r = subprocess.run(webkit.missing_argv(src, ["fast/a.html?x=1", "b.html", "fast/gone.html", "nope"]), stdout=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(r.stdout, "fast/gone.html\nnope\n")
            os.makedirs(src + "/JSTests/stress")
            open(src + "/JSTests/stress/s.js", "w").close()
            r = subprocess.run(webkit.missing_argv(src, ["stress/s.js", "JSTests/stress/s.js", "stress/gone.js"], "JSTests"), stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(r.stdout, "stress/gone.js\n")
