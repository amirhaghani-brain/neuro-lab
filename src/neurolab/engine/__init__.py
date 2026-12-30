"""NeuroLab's engine. It needs NumPy only, and every part of it can be used from a script.

====================  ==========================================================================
``language``          equations, model files and the Neuro language
``neurons``           one neuron: point models, neurons with all their branches, electrodes
``networks``          many neurons, maps of their behaviour, and devices that listen and answer
``brains``            the whole brain, programs for it, and the workshop that builds one from data
``analysis``          what a recording says, fits, and whether to trust them
``files``             opening and saving recordings, open data, practice data
``translate``         the same model in another language
``accuracy``          known answers, calculated again on this computer
``recording.py``      the container that every result comes in
``runs.py``           saving, finding, repeating and comparing results
``stage.py``          what a script shows in the Studio
``together.py``       many simulations at once, one on each processor
====================  ==========================================================================
"""
