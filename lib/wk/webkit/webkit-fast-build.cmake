# Speeds up WebKit CMake + Ninja builds without editing the WebKit tree.
# Use: cmake ... -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<this file>
#
# 1. ccache launcher that tolerates -ivfsoverlay (public macOS SDK builds).
# 2. Stops every JavaScriptCore compile from waiting for LLIntAssembly.h.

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
