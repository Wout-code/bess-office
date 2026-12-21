"""Naive forecast error of load and PV, for 'Why forecasting is not the next step' in docs/findings.md."""

from bess_office.inputs import load_inputs

QUARTERS_PER_DAY = 96
QUARTERS_PER_WEEK = 7 * QUARTERS_PER_DAY


# calculates the mean absolute error of a naive forecast that uses the value from lag_steps earlier as the forecast for the current value.
def relative_mae(actual, lag_steps):
    """Mean |actual - value lag_steps earlier| divided by mean actual."""
    forecast = actual.shift(lag_steps)
    valid = forecast.notna()
    return (actual[valid] - forecast[valid]).abs().mean() / actual[valid].mean()


# prints the outputs
inputs = load_inputs()
print(f"Load, last week: {relative_mae(inputs.load_kwh, QUARTERS_PER_WEEK):.1%}")
print(f"Load, yesterday: {relative_mae(inputs.load_kwh, QUARTERS_PER_DAY):.1%}")
print(f"PV,   yesterday: {relative_mae(inputs.pv_kwh, QUARTERS_PER_DAY):.1%}")
