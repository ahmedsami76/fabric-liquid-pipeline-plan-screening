"""Liquid Pipeline Scenario Lab: the shared calculation code.

One package serves the local workshop, the tests and the Fabric notebooks. It needs Python 3.10 or newer and
numpy, and nothing else. Everything it generates is synthetic and fictional: one invented line, ordinal station
labels, abstract plan choices, fictional currency units.

The stand-in generator in physics.py is NOT a hydraulic solver. docs/22-limitations-and-evidence.md says what it
leaves out.
"""

__version__ = "2.2.0"
# The version of the calculation code that is written into every model version and scoring run. It changes
# when a change to this package can change a number; tools/build_fabric.py embeds the package under it.
CODE_VERSION = "scenario-lab-code-2.0.0"
