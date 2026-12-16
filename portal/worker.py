#!/usr/bin/env python3
"""Run the drawing worker as its own process.  python worker.py  (from the portal/ folder)"""
import logging, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import worker

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(message)s')
    worker.loop()
