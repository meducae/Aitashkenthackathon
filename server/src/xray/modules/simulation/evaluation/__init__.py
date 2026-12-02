"""Detector evaluation on the virtual market.

truth_store  the hidden truth table (sim.truth_events): written with a finished run, read only by service.py
detect       production detectors on simulated observations (obs.* tables of an artefact, never the truth)
scoring      card-to-truth matching and metrics (pure functions)
service      evaluation requests, split seeds, sweeps, persistence in sim.detector_evaluations"""
