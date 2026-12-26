function [y, rate, bits] = decode_band(name, low, high, count, peak)
% Rebuild the signal encode_band stored. The other half of the spectrum
% is the mirror image, since the signal is real.
[pair, rate] = audioread(name);
info = audioinfo(name);
bits = info.BitsPerSample;
band = 1 + (round(count*low/rate):round(count*high/rate));
Y = zeros(count, 1);
Y(band) = peak*(pair(:,1) + 1j*pair(:,2));
mirrored = band(band > 1);
Y(count + 2 - mirrored) = conj(Y(mirrored));
y = real(ifft(Y));
end
