function [f, X] = scaled_dft(x, points, rate)
% The transform of a sampled signal, scaled by the sample time.
% f is a row of frequencies in Hz, X a column.
f = (0:points-1)*rate/points;
X = fft(x(:), points)/rate;
end
