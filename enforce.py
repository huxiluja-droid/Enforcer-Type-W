"""Enforcer v0.5.1 for Linux x86-64.   python3 enforce.py --folder my-project script.py"""
import os, runpy, sys
sys.dont_write_bytecode = True
core = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core", "enforce.py")
sys.path.insert(0, os.path.dirname(core)); runpy.run_path(core, run_name="__main__")
