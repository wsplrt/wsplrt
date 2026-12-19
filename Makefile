CXX ?= g++
PYTHON ?= python3
PYTHON27 ?= python2.7
CPPFLAGS += -Inative/include
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
BUILD_DIR := build
TEST_BIN := $(BUILD_DIR)/wotgp-tests
SHARED_LIB := $(BUILD_DIR)/libwotgp.so
CORE_SOURCES := native/src/gamepad.cpp native/src/c_api.cpp native/src/client_api.cpp
TEST_SOURCES := native/tests/test_gamepad.cpp
HEADERS := $(shell find native/include -type f -name '*.h')

.PHONY: all test test-cpp test-c-api test-windows-syntax test-python release shared clean

all: test

test: test-cpp test-c-api test-windows-syntax test-python

test-cpp: $(TEST_BIN)
	./$(TEST_BIN)

test-c-api: $(SHARED_LIB)
	$(PYTHON) native/tests/test_c_api.py ./$(SHARED_LIB)

test-windows-syntax:
	$(CXX) $(CPPFLAGS) -Itests/win32-stubs $(CXXFLAGS) -D_WIN32 -fsyntax-only native/src/client_api.cpp native/windows/xinput_backend.cpp

test-python: $(SHARED_LIB)
	$(PYTHON) -m unittest discover -s tests -p 'test_*.py'
	$(PYTHON27) tests/run_py27.py

release:
	$(PYTHON) tools/build_release.py --python27 $(PYTHON27)

shared: $(SHARED_LIB)

$(TEST_BIN): $(CORE_SOURCES) $(TEST_SOURCES) $(HEADERS) | $(BUILD_DIR)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $(CORE_SOURCES) $(TEST_SOURCES) -o $@

$(SHARED_LIB): $(CORE_SOURCES) $(HEADERS) | $(BUILD_DIR)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -fPIC -shared $(CORE_SOURCES) -o $@

$(BUILD_DIR):
	mkdir -p $@

clean:
	rm -rf $(BUILD_DIR)
