CXX ?= g++
PYTHON ?= python3
CPPFLAGS += -Inative/include
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror
BUILD_DIR := build
TEST_BIN := $(BUILD_DIR)/wotgp-tests
SHARED_LIB := $(BUILD_DIR)/libwotgp.so
CORE_SOURCES := native/src/gamepad.cpp native/src/c_api.cpp
TEST_SOURCES := native/tests/test_gamepad.cpp
HEADERS := $(shell find native/include -type f -name '*.h')

.PHONY: all test test-cpp test-c-api shared clean

all: test

test: test-cpp test-c-api

test-cpp: $(TEST_BIN)
	./$(TEST_BIN)

test-c-api: $(SHARED_LIB)
	$(PYTHON) native/tests/test_c_api.py ./$(SHARED_LIB)

shared: $(SHARED_LIB)

$(TEST_BIN): $(CORE_SOURCES) $(TEST_SOURCES) $(HEADERS) | $(BUILD_DIR)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $(CORE_SOURCES) $(TEST_SOURCES) -o $@

$(SHARED_LIB): $(CORE_SOURCES) $(HEADERS) | $(BUILD_DIR)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -fPIC -shared $(CORE_SOURCES) -o $@

$(BUILD_DIR):
	mkdir -p $@

clean:
	rm -rf $(BUILD_DIR)
