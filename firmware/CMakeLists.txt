# rns-gateway firmware: ESP-IDF project. Build with build.py (it handles the
# space in this repo's path and the QEMU / hardware configurations).
cmake_minimum_required(VERSION 3.22)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(rns_gateway)
