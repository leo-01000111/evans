function [count, peak] = encode_band(y, rate, bits, low, high, name)
% Store the spectrum between low and high as a two-channel sound file:
% the real part on the left, the imaginary part on the right.
Y = fft(y(:));
count = numel(Y);
band = 1 + (round(count*low/rate):round(count*high/rate));
pair = [real(Y(band)) imag(Y(band))];
peak = 1.01*max(abs(pair(:)));
audiowrite(name, pair/peak, rate, 'BitsPerSample', bits);
end
