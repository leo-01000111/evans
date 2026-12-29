%% Speed control of a DC motor: the answers
% The sheet: https://evans.leongorecki.eu/lab.html
% Parts 4 and 5 use the block diagram, motor_lab.evx.

%% 1. The motor on its own
K = 0.04;  R = 2;  L = 0.02;  J = 1e-4;  b = 1e-3;
s = tf('s');

% G = 20000/(s^2 + 110 s + 1800) = 20000/((s + 20)(s + 90))
G = K/((L*s + R)*(J*s + b) + K^2)
motor_poles = pole(G)
speed_per_volt = dcgain(G)          % 11.1 rad/s per volt
top_speed = 12*speed_per_volt       % 133 rad/s
time_constant = 1/20                % the slow pole: 0.05 s

%% 2. Proportional control
% Closed loop: s^2 + 110 s + 1800 + 20000 Kp.
% 2 zeta wn = 110 and zeta = 0.7 give wn = 78.6 rad/s.
wn = 110/(2*0.7)
Kp = (wn^2 - 1800)/20000            % 0.219
T1 = feedback(Kp*G, 1);
error_P = 1 - dcgain(T1)            % 0.29: the speed stops 29 % short
info_P = stepinfo(T1)

%% 3. Add the integral
% C = Kp (s + Ki/Kp)/s. With Ki/Kp = 20 its zero cancels the motor's slow
% pole and leaves s^2 + 90 s + 20000 Kp.
wn = 90/(2*0.7)
Kp = wn^2/20000                     % 0.207; the sheet rounds it to 0.2
Kp = 0.2;
Ki = 20*Kp
C = Kp + Ki/s;
T2 = feedback(C*G, 1);
error_PI = 1 - dcgain(T2)
info_PI = stepinfo(T2)
[Gm, phase_margin, Wcg, crossover] = margin(C*G)
figure; step(T1, T2); legend('P', 'PI')

%% 4. The 12 V supply
% The first voltage asked for is Kp times the step in the setpoint.
first_voltage_50 = Kp*50            % 10 V: the supply can give it
first_voltage_100 = Kp*100          % 20 V: it cannot

%% 5. A load on the shaft
% From the load torque to the speed, with the loop closed by Kp alone.
drop_P = 0.02*R/(R*b + K^2 + K*Kp)  % 3.4 rad/s
