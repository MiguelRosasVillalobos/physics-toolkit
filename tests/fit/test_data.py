import numpy as np
import pandas as pd
from phystools.fit import (
    prepare_xy,
)

def test_scaling_and_sorting():
    data = pd.DataFrame(
        [
            [2.0, 10.0],
            [0.0, 20.0],
            [1.0, 30.0],
        ]
    )
    x, y = prepare_xy(
        data,
        x_column=0,
        y_column=1,
        x_scale=2.0,
        y_scale=0.5,
    )
    assert np.allclose(
        x,
        [0.0, 2.0, 4.0],
    )
    assert np.allclose(
        y,
        [10.0, 15.0, 5.0],
    )

def test_nan_removal():
    data = pd.DataFrame(
        [
            [0.0, 1.0],
            [1.0, np.nan],
            [2.0, 5.0],
        ]
    )
    x, y = prepare_xy(
        data,
        x_column=0,
        y_column=1,
    )
    assert len(x) == 2
    assert len(y) == 2
