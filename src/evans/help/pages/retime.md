# retime

Give a timetable other row times.

## Syntax

    TT2 = retime(TT, step, method)
    TT2 = retime(TT, times, method)
    TT2 = retime(TT, 'regular', method, 'TimeStep', dt)
    TT2 = retime(TT, 'regular', method, 'SampleRate', fs)

## Description

`step` is `'yearly'`, `'quarterly'`, `'monthly'`, `'weekly'`, `'daily'`, `'hourly'`, `'minutely'` or `'secondly'`.

The method either fills in the new times or gathers the rows between them:

- `'linear'`, `'spline'`, `'pchip'`: interpolate.
- `'nearest'`, `'previous'`, `'next'`: take the value of that row.
- `'fillwithmissing'` (used when none is given), `'fillwithconstant'` with `'Constant', c`.
- `'mean'`, `'sum'`, `'min'`, `'max'`, `'median'`, `'mode'`, `'prod'`, `'count'`, `'firstvalue'`, `'lastvalue'`: of the rows from one time up to the next.

`'EndValues'`, `'IncludedEdge'` and a function handle as the method are not supported.

## Example

```matlab
t = datetime(2024,1,1) + hours([0 7 26 30])';
TT = timetable(t, [1;2;3;4]);
retime(TT, 'daily', 'mean')
```

## See also

[timetable](timetable) · [interp1](interp1)
