%% Speed control of a DC motor
% The sheet: https://evans.leongorecki.eu/lab.html
% Run one section at a time with Ctrl+Enter, starting with section 1.

%% 1. The motor on its own
K = 0.04;     % torque constant (N m/A), also the back-EMF constant (V s/rad)
R = 2;        % winding resistance (ohm)
L = 0.02;     % winding inductance (H)
J = 1e-4;     % inertia of rotor and load (kg m^2)
b = 1e-3;     % viscous friction (N m s/rad)

s = tf('s');

% From the voltage (V) to the speed (rad/s).
G = K/((L*s + R)*(J*s + b) + K^2)
pole(G)
dcgain(G)
figure; step(G)

%% 2. Proportional control
Kp = 0.05;    % replace with the gain you calculated
T1 = feedback(Kp*G, 1);
pole(T1)
dcgain(T1)
stepinfo(T1)
figure; step(T1)

%% 3. Add the integral
Kp = 0.05;    % replace both with your values
Ki = 0.1;
C = Kp + Ki/s;
T2 = feedback(C*G, 1);
damp(T2)
stepinfo(T2)
figure; step(T1, T2); legend('P', 'PI')
figure; margin(C*G)
