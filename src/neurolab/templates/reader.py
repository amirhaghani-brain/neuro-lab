import numpy as np

import neurolab as nl

endings = [".amp"]                    # which files it opens: change this to yours


def read(path):
    """Two bytes for each sample, 20,000 samples a second, as many recorders write them."""
    volts = np.fromfile(path, dtype="<i2") * 0.195        # one step of this recorder is 0.195 uV
    return {"rate": 20000, "voltage_uv": volts}
