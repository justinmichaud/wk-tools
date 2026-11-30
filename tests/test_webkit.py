import os
import subprocess
import tempfile
import unittest

from wk import webkit
from wk.core.errors import Refused

SRC, OUT = "/w/x/src", "/w/x/build"
RELEASE = ('-DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_C_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG" '
           '-DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O3 -g -DNDEBUG" -DDEBUG_FISSION=ON')
FAST = "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + webkit.FAST_BUILD
COMMON = "-DDEVELOPER_MODE=ON -DUSE_VULKAN=OFF -DENABLE_THUNDER=OFF -DCMAKE_Swift_NUM_THREADS=1"
CCACHE = ["CC=clang", "CXX=clang++", "WEBKIT_OUTPUTDIR=/w/x/build/JSCOnly/Release", "CCACHE_DIR=/w/x/build/ccache",
          "CCACHE_SLOPPINESS=pch_defines,time_macros,include_file_mtime,include_file_ctime", "CCACHE_NOHASHDIR=true"]


class TestPresets(unittest.TestCase):
    def test_the_names_and_which_kind_of_machine_builds_each(self):
        self.assertEqual(webkit.names(), ["jsc-debug", "jsc-release", "gtk-debug", "gtk-release", "wpe-release", "mac-debug", "mac-release"])
        self.assertEqual((webkit.names("linux"), webkit.names("mac")),
                         (["jsc-debug", "jsc-release", "gtk-debug", "gtk-release", "wpe-release"], ["jsc-debug", "jsc-release", "mac-debug", "mac-release"]))

    def test_the_memory_of_a_job_is_by_build_system_and_port(self):
        self.assertEqual([webkit.resolve(name, kind).mb_per_job for name, kind in (("jsc-release", "linux"), ("gtk-debug", "linux"),
                                                                                  ("jsc-release", "mac"), ("mac-debug", "mac"))],
                         [1536, 4608, 1536, 3072])

    def test_an_unknown_preset_is_refused_listing_the_names(self):
        self.assertRaisesRegex(Refused, "no preset named jsc-fast: the presets are jsc-debug, jsc-release, gtk-debug, gtk-release, "
                                        "wpe-release, mac-debug, mac-release", webkit.resolve, "jsc-fast", "linux")

    def test_a_preset_this_kind_of_machine_cannot_build_is_refused_naming_those_it_can(self):
        self.assertRaisesRegex(Refused, "mac-release builds on a mac server, and this one is linux: the presets that build here are "
                                        "jsc-debug, jsc-release, gtk-debug, gtk-release, wpe-release", webkit.resolve, "mac-release", "linux")
        self.assertRaisesRegex(Refused, "gtk-debug builds on a linux server, and this one is mac: the presets that build here are "
                                        "jsc-debug, jsc-release, mac-debug, mac-release", webkit.resolve, "gtk-debug", "mac")


class TestBuild(unittest.TestCase):
    def build(self, name, kind, jobs=8):
        return webkit.build_argv(webkit.resolve(name, kind), SRC, OUT, jobs)

    def test_a_cmake_jsc_build(self):
        self.assertEqual(self.build("jsc-release", "linux"),
                         ["env"] + CCACHE + ["NUMBER_OF_PROCESSORS=8", "WEBKIT_NINJA_LINK_MAX=1",
                                             "Tools/Scripts/build-webkit", "--no-fatal-warnings", "--use-ccache", "--jsc-only", "--release",
                                             "--cmakeargs=%s %s %s" % (COMMON, RELEASE, FAST), "--makeargs=-j8"])

    def test_a_debug_build_pins_no_optimisation(self):
        self.assertEqual(self.build("jsc-debug", "linux")[-4:], ["--jsc-only", "--debug", "--cmakeargs=%s %s" % (COMMON, FAST), "--makeargs=-j8"])
        self.assertEqual(self.build("gtk-debug", "linux")[-4:], ["--gtk", "--debug", "--cmakeargs=" + COMMON, "--makeargs=-j8"])

    def test_a_full_port_does_not_ask_webkit_for_ccache(self):
        argv = self.build("wpe-release", "linux", 3)
        self.assertEqual(argv[7:], ["NUMBER_OF_PROCESSORS=3", "WEBKIT_NINJA_LINK_MAX=1", "Tools/Scripts/build-webkit",
                                    "--no-fatal-warnings", "--wpe", "--release",
                                    "--cmakeargs=%s %s -DENABLE_WPE_PLATFORM=ON" % (COMMON, RELEASE),
                                    "--makeargs=-j3"])
        self.assertEqual(self.build("gtk-release", "linux")[-2], "--cmakeargs=%s %s" % (COMMON, RELEASE))

    def test_xcode_is_told_its_jobs(self):
        self.assertEqual(self.build("mac-release", "mac", 6), ["env", "WEBKIT_OUTPUTDIR=/w/x/build/Release", "Tools/Scripts/build-webkit", "--release", "-jobs", "6"])

    def test_a_macs_jsc_is_cmake_by_upstreams_preset_with_wks_file_included_building_jsc_alone(self):
        included = os.path.join(os.path.dirname(os.path.abspath(webkit.__file__)), "webkit-fast-build.cmake")
        for name, upstream, built in (("jsc-debug", "mac-dev-debug", "Debug"), ("jsc-release", "mac-dev-release", "Release")):
            self.assertEqual(self.build(name, "mac", 6),
                             ["env", "PATH=/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin", "CCACHE_DIR=/w/x/build/ccache", "sh", "-c",
                              'test -e "$0/build.ninja" || cmake -B "$0" "$@" || exit; exec cmake --build "$0" --target jsc -j6',
                              "/w/x/build/cmake-mac/" + built, "--preset", upstream, "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + included])
        self.assertTrue(os.path.isfile(included))

    def test_a_macs_jsc_is_configured_once_then_built_and_a_configure_that_fails_is_the_builds_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, calls = tmp + "/build", tmp + "/calls"
            with open(tmp + "/cmake", "w") as f:     # configures by writing build.ninja, unless told to fail
                f.write('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n[ "$1" = --build ] && exit 0\n[ -n "$FAIL" ] && exit 7\n'
                        'mkdir -p "$2" && touch "$2/build.ninja"\n')
            os.chmod(tmp + "/cmake", 0o755)
            argv = webkit.build_argv(webkit.resolve("jsc-debug", "mac"), SRC, out, 6)[3:]     # after env and its two settings
            configure = "-B %s/cmake-mac/Debug --preset mac-dev-debug -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=%s" % (out, webkit.FAST_BUILD)
            build = "--build %s/cmake-mac/Debug --target jsc -j6" % out
            env = {"PATH": tmp + ":" + os.environ["PATH"], "CALLS": calls}
            self.assertEqual(subprocess.run(argv, env=dict(env, FAIL="1")).returncode, 7)
            self.assertEqual(subprocess.run(argv, env=env).returncode, 0)
            self.assertEqual(subprocess.run(argv, env=env).returncode, 0)
            with open(calls) as f:
                self.assertEqual(f.read().splitlines(), [configure, configure, build, build])

    def test_the_included_file_is_in_linuxs_jsc_builds_alone(self):
        for name in webkit.names("linux"):
            self.assertEqual("webkit-fast-build" in " ".join(self.build(name, "linux")), name.startswith("jsc-"), name)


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


class TestTest(unittest.TestCase):
    def test_jsc_tests_take_no_path_so_the_tests_named_become_one_filter_and_only_then_are_the_test_programs_skipped(self):
        head = ["env", "WEBKIT_OUTPUTDIR=/w/x/build/JSCOnly/Release", "Tools/Scripts/run-javascriptcore-tests", "--jsc-only", "--release", "--no-build",
                "--no-fail-fast", "--child-processes=4"]
        preset = webkit.resolve("jsc-release", "linux")
        self.assertEqual(webkit.test_argv(preset, OUT, 4, []), head)
        self.assertEqual(webkit.test_argv(preset, OUT, 4, ["JSTests/stress/a.js", "--quick", "wasm.yaml/x"]),
                         head + ["--jsc-stress", "--mozilla-tests", "--filter", r"^(stress/a\.js|wasm\.yaml/x)(\..*)?$", "--quick"])
        self.assertEqual(webkit.test_argv(preset, OUT, 4, ["--memory-limited"]), head + ["--memory-limited"])

    def test_layout_tests_render_in_software_on_a_cmake_port_and_take_their_words_as_they_are(self):
        self.assertEqual(webkit.test_argv(webkit.resolve("wpe-release", "linux"), OUT, 2, ["fast/dom", "--verbose"]),
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/WPE/Release", "LIBGL_ALWAYS_SOFTWARE=1", "GALLIUM_DRIVER=llvmpipe", "WEBKIT_DISABLE_DMABUF_RENDERER=1",
                          "Tools/Scripts/run-webkit-tests", "--wpe", "--release", "--no-build", "--no-retry-failures", "--child-processes=2",
                          "fast/dom", "--verbose"])
        self.assertEqual(webkit.test_argv(webkit.resolve("mac-debug", "mac"), OUT, 2, [])[:4],
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/Debug/Debug", "Tools/Scripts/run-webkit-tests", "--debug"])

    def test_xcode_builds_a_configurations_products_under_the_builds_outputdir_and_the_scripts_are_given_that(self):
        preset = webkit.resolve("mac-release", "mac")
        self.assertEqual(webkit.build_argv(preset, "/w/x/src", OUT, 6)[1], "WEBKIT_OUTPUTDIR=/w/x/build/Release")
        self.assertEqual(webkit.test_argv(preset, OUT, 2, [])[:3],
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/Release/Release", "Tools/Scripts/run-webkit-tests"])

    def test_a_macs_named_jsc_tests_need_jsc_alone_and_its_whole_suite_has_upstreams_script_build_the_test_programs_sized(self):
        self.assertEqual(webkit.test_argv(webkit.resolve("jsc-debug", "mac"), OUT, 10, ["JSTests/stress/a.js"]),
                         ["env", "WEBKIT_OUTPUTDIR=/w/x/build/cmake-mac/Debug", "Tools/Scripts/run-javascriptcore-tests", "--debug", "--no-build",
                          "--no-fail-fast", "--child-processes=10", "--jsc-stress", "--mozilla-tests", "--filter", r"^(stress/a\.js)(\..*)?$"])
        for name, flag, built in (("jsc-debug", "--debug", "Debug"), ("jsc-release", "--release", "Release")):
            self.assertEqual(webkit.test_argv(webkit.resolve(name, "mac"), OUT, 10, ["--memory-limited"]),
                             ["env", "PATH=/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin", "CCACHE_DIR=/w/x/build/ccache",
                              "WEBKIT_OUTPUTDIR=/w/x/build/cmake-mac/" + built, "Tools/Scripts/run-javascriptcore-tests", flag, "--cmake",
                              "--makeargs=-j10", "--no-fail-fast", "--child-processes=10", "--memory-limited"])

    def test_the_words_that_name_tests_are_those_that_are_not_options(self):
        self.assertEqual(webkit.paths(["fast/dom", "--verbose", "a.html?q=1"]), ["fast/dom", "a.html?q=1"])

    def test_the_existence_check_prints_the_tests_that_are_nowhere(self):
        with tempfile.TemporaryDirectory() as src:
            os.makedirs(src + "/LayoutTests/fast")
            for path in ("/LayoutTests/fast/a.html", "/b.html"):
                open(src + path, "w").close()
            r = subprocess.run(webkit.missing_argv(src, ["fast/a.html?x=1", "b.html", "fast/gone.html", "nope"]), stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(r.stdout, "fast/gone.html\nnope\n")
