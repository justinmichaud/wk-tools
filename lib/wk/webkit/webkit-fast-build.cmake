# Speeds up WebKit CMake + Ninja builds without editing the WebKit tree.
# Use: cmake ... -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<this file>
#
# 1. ccache launcher that tolerates -ivfsoverlay (public macOS SDK builds).
# 2. Stops every JavaScriptCore compile from waiting for LLIntAssembly.h.
# 3. Stops JavaScriptCore's generated sources, and so its compiles, from
#    waiting for every WTF and bmalloc object (not on a Mac: not measured there).

if (APPLE)
    find_program(_wk_fast_ccache ccache)
    if (_wk_fast_ccache AND NOT "$ENV{WK_USE_CCACHE}" STREQUAL "NO" AND NOT CMAKE_CXX_COMPILER_LAUNCHER)
        set(_wk_fast_launcher "${CMAKE_BINARY_DIR}/wk-fast-ccache-launcher")
        # Same as the launcher Source/cmake/WebKitCCache.cmake generates, plus the
        # ivfsoverlay sloppiness; without it ccache refuses every compile that
        # passes -ivfsoverlay.
        file(CONFIGURE OUTPUT "${_wk_fast_launcher}" CONTENT
"#!/bin/sh
export CCACHE_BASEDIR='${CMAKE_SOURCE_DIR}'
export CCACHE_NOHASHDIR=true
export CCACHE_PCH_EXTSUM=true
export CCACHE_DEPEND=true
export CCACHE_SLOPPINESS='pch_defines,time_macros,include_file_mtime,include_file_ctime,ivfsoverlay'
for arg; do
    if [ \"$arg\" = \"-emit-pch\" ]; then
        exec \"$@\"
    fi
done
exec '${_wk_fast_ccache}' \"$@\"
" @ONLY)
        file(CHMOD "${_wk_fast_launcher}" PERMISSIONS
            OWNER_READ OWNER_WRITE OWNER_EXECUTE GROUP_READ GROUP_EXECUTE WORLD_READ WORLD_EXECUTE)
        foreach (_lang C CXX ASM OBJC OBJCXX)
            set(CMAKE_${_lang}_COMPILER_LAUNCHER "${_wk_fast_launcher}")
        endforeach ()
    endif ()
endif ()

# JavaScriptCore links the LowLevelInterpreterLib object-library target, so
# Ninja orders every JavaScriptCore compile after that target's generated
# header (LLIntAssembly.h, ~20s of serial Ruby). Only LowLevelInterpreter.cpp
# includes it. Link the object file directly instead of the target.
function(_wk_fast_unblock_javascriptcore)
    if (NOT CMAKE_GENERATOR MATCHES "Ninja" OR NOT TARGET JavaScriptCore OR NOT TARGET LowLevelInterpreterLib)
        return ()
    endif ()
    get_target_property(_type JavaScriptCore TYPE)
    get_target_property(_libs JavaScriptCore LINK_LIBRARIES)
    if (NOT _type STREQUAL "SHARED_LIBRARY" OR NOT "LowLevelInterpreterLib" IN_LIST _libs)
        return ()
    endif ()
    foreach (_target JavaScriptCore JavaScriptCoreJIT)
        if (TARGET ${_target})
            get_target_property(_libs ${_target} LINK_LIBRARIES)
            if (_libs)
                list(REMOVE_ITEM _libs LowLevelInterpreterLib)
                set_property(TARGET ${_target} PROPERTY LINK_LIBRARIES "${_libs}")
            endif ()
        endif ()
    endforeach ()
    target_link_options(JavaScriptCore PRIVATE $<TARGET_OBJECTS:LowLevelInterpreterLib>)
    set_property(TARGET JavaScriptCore APPEND PROPERTY LINK_DEPENDS $<TARGET_OBJECTS:LowLevelInterpreterLib>)
    message(STATUS "wk-fast-build: JavaScriptCore compiles no longer wait for LLIntAssembly.h")
endfunction()
cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL _wk_fast_unblock_javascriptcore)

# The commands that generate JavaScriptCore's sources (the .lut.h tables, the
# builtins, the inspector's files) are scripts over the source tree, yet Ninja
# runs them only after every WTF and bmalloc object is compiled: CMake orders a
# custom command after all that its target depends on, and theirs is
# JavaScriptCore. Every JavaScriptCore compile waits for them in turn. CMake
# orders a command that several targets use after only what all of them depend
# on, so a target that depends on nothing and names the same files frees them.
# It has to be made in JavaScriptCore's own directory, which a file included at
# the top is in only while a variable read there is being watched.
function(_wk_fast_unblock_derived_sources)
    if (NOT CMAKE_GENERATOR MATCHES "Ninja" OR NOT TARGET JavaScriptCore)
        return ()
    endif ()
    set(_generated)
    foreach (_target JavaScriptCore JavaScriptCoreJIT)
        if (TARGET ${_target})
            get_target_property(_sources ${_target} SOURCES)
            foreach (_source IN LISTS _sources)
                get_source_file_property(_is_generated "${_source}" GENERATED)
                if (_is_generated)
                    list(APPEND _generated "${_source}")
                endif ()
            endforeach ()
        endif ()
    endforeach ()
    if (_generated)
        add_custom_target(wk-fast-javascriptcore-derived-sources DEPENDS ${_generated})
        message(STATUS "wk-fast-build: JavaScriptCore's generated sources no longer wait for WTF's objects")
    endif ()
endfunction()
function(_wk_fast_in_javascriptcore)
    get_property(_seen GLOBAL PROPERTY _wk_fast_in_javascriptcore)
    if (NOT _seen AND CMAKE_CURRENT_SOURCE_DIR STREQUAL "${CMAKE_SOURCE_DIR}/Source/JavaScriptCore")
        set_property(GLOBAL PROPERTY _wk_fast_in_javascriptcore 1)
        cmake_language(DEFER CALL _wk_fast_unblock_derived_sources)
    endif ()
endfunction()
# Not on a Mac, where WTF's Swift module is among what the commands wait for and nothing is measured.
if (NOT APPLE)
    variable_watch(JAVASCRIPTCORE_DIR _wk_fast_in_javascriptcore)
endif ()
