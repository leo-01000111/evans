# Evans help

Reference pages for the functions you can call at the Evans console and in MATLAB scripts, grouped by what they do.

## Using this window

Each function has a page with its calling forms, a description of what Evans does with each one, a short example and links to related functions. Type in the search box to filter the tree on the left by name and by the text of the pages, and press Enter to open the first match. Every example has a Run link that runs it in the console as if you had typed it there, and a Copy link that puts it on the clipboard. In the script editor, Ctrl+click a function name to open its page directly. F1 and Help, Documentation open this overview. Every keyboard shortcut is on the [shortcuts](shortcuts) page, and Ctrl+K searches every action by name.

## Build

[tf](tf) · [ss](ss) · [zpk](zpk) · [tf2ss](tf2ss) · [ss2tf](ss2tf) · [pade](pade) · [pid](pid) · [lead](lead) · [lag](lag)

## Connect

[series](series) · [parallel](parallel) · [feedback](feedback) · [minreal](minreal)

## Inspect

[pole](pole) · [zero](zero) · [damp](damp) · [dcgain](dcgain) · [stepinfo](stepinfo) · [margin](margin) · [allmargin](allmargin) · [bandwidth](bandwidth) · [routh](routh) · [jury](jury) · [errconst](errconst) · [mpsplit](mpsplit)

## Time

[step](step) · [impulse](impulse) · [lsim](lsim) · [initial](initial) · [ramp](ramp)

## Frequency

[bode](bode) · [nyquist](nyquist) · [nichols](nichols) · [pzmap](pzmap) · [rlocus](rlocus)

## State space

[ctrb](ctrb) · [obsv](obsv) · [gram](gram) · [hsvd](hsvd) · [balred](balred) · [canon](canon) · [isctrb](isctrb) · [isobsv](isobsv)

## Design

[place](place) · [acker](acker) · [lqr](lqr) · [lqi](lqi) · [lqe](lqe) · [kalman](kalman) · [estim](estim) · [zn](zn) · [mtune](mtune)

## Discrete

[c2d](c2d) · [d2c](d2c) · [deadbeat](deadbeat)

## Simulink

[sim](sim) · [linearize](linearize)

## Simulink models

[new_system](new_system) · [load_system](load_system) · [open_system](open_system) · [save_system](save_system) · [get_param](get_param) · [set_param](set_param) · [add_block](add_block) · [add_line](add_line) · [delete_block](delete_block) · [find_system](find_system) · [close_system](close_system) · [gcs](gcs) · [delete_line](delete_line)

## Apps

[pidtune](pidtune) · [ltiview](ltiview) · [sisotool](sisotool) · [pidtuner](pidtuner)

## Model data

[tfdata](tfdata) · [zpkdata](zpkdata) · [ssdata](ssdata) · [evalfr](evalfr) · [freqresp](freqresp) · [isstable](isstable) · [covar](covar) · [get](get) · [set](set) · [c2dOptions](c2dOptions) · [db](db) · [mag2db](mag2db) · [db2mag](db2mag) · [getPeakGain](getPeakGain) · [issiso](issiso) · [isct](isct) · [isdt](isdt) · [isproper](isproper) · [ss2ss](ss2ss) · [hinfnorm](hinfnorm) · [gensig](gensig) · [lsiminfo](lsiminfo) · [ord2](ord2) · [filt](filt) · [piddata](piddata) · [db2pow](db2pow) · [pow2db](pow2db)

## Block diagrams in code

[connect](connect) · [sumblk](sumblk) · [append](append) · [augstate](augstate) · [reg](reg)

## More on a model

[bodemag](bodemag) · [sigma](sigma) · [rlocfind](rlocfind) · [tzero](tzero) · [d2d](d2d)

## Plot options

[bodeoptions](bodeoptions) · [nyquistoptions](nyquistoptions) · [timeoptions](timeoptions) · [pzoptions](pzoptions) · [sgrid](sgrid) · [zgrid](zgrid)

## Arrays

[zeros](zeros) · [ones](ones) · [eye](eye) · [rand](rand) · [linspace](linspace) · [logspace](logspace) · [size](size) · [length](length) · [numel](numel) · [reshape](reshape) · [repmat](repmat) · [magic](magic) · [rot90](rot90) · [ismatrix](ismatrix) · [true](true) · [false](false) · [cat](cat) · [permute](permute) · [squeeze](squeeze) · [ndgrid](ndgrid) · [ndims](ndims) · [accumarray](accumarray) · [blkdiag](blkdiag) · [maxk](maxk) · [mink](mink) · [mat2cell](mat2cell) · [toeplitz](toeplitz) · [hankel](hankel) · [perms](perms) · [issorted](issorted) · [gradient](gradient) · [del2](del2) · [unique](unique) · [flip](flip) · [fliplr](fliplr) · [flipud](flipud) · [isempty](isempty) · [randn](randn) · [vertcat](vertcat) · [horzcat](horzcat) · [isrow](isrow) · [iscolumn](iscolumn) · [isvector](isvector) · [isscalar](isscalar) · [istril](istril) · [istriu](istriu) · [isdiag](isdiag) · [topkrows](topkrows) · [hilb](hilb) · [invhilb](invhilb) · [bsxfun](bsxfun) · [shiftdim](shiftdim) · [ipermute](ipermute) · [pascal](pascal) · [hadamard](hadamard) · [uniquetol](uniquetol) · [ismembertol](ismembertol)

## Maths

[abs](abs) · [sqrt](sqrt) · [exp](exp) · [sum](sum) · [mean](mean) · [max](max) · [min](min) · [sort](sort) · [find](find) · [cumsum](cumsum) · [diff](diff) · [roots](roots) · [poly](poly) · [polyval](polyval) · [conv](conv) · [inv](inv) · [det](det) · [eig](eig) · [all](all) · [ceil](ceil) · [log10](log10) · [log2](log2) · [gt](gt) · [nan](nan) · [xor](xor) · [complex](complex) · [typecast](typecast) · [cummax](cummax) · [cummin](cummin) · [sec](sec) · [csc](csc) · [cot](cot) · [asinh](asinh) · [acosh](acosh) · [atanh](atanh) · [sind](sind) · [cosd](cosd) · [tand](tand) · [expm1](expm1) · [log1p](log1p) · [fft2](fft2) · [ifft2](ifft2) · [conv2](conv2) · [gammainc](gammainc) · [besselj](besselj) · [integral3](integral3) · [bvp4c](bvp4c) · [deval](deval) · [griddedInterpolant](griddedInterpolant) · [scatteredInterpolant](scatteredInterpolant) · [cart2pol](cart2pol) · [pdepe](pdepe) · [gallery](gallery) · [round](round) · [floor](floor) · [fix](fix) · [mod](mod) · [rem](rem) · [sign](sign) · [hypot](hypot) · [sin](sin) · [cos](cos) · [tan](tan) · [asin](asin) · [acos](acos) · [atan](atan) · [atan2](atan2) · [sinh](sinh) · [cosh](cosh) · [tanh](tanh) · [log](log) · [deg2rad](deg2rad) · [rad2deg](rad2deg) · [prod](prod) · [cumprod](cumprod) · [cumtrapz](cumtrapz) · [any](any) · [isnan](isnan) · [isinf](isinf) · [isfinite](isfinite) · [angle](angle) · [conj](conj) · [real](real) · [imag](imag) · [nextpow2](nextpow2) · [pow2](pow2) · [realsqrt](realsqrt) · [reallog](reallog) · [realpow](realpow) · [pol2cart](pol2cart) · [cart2sph](cart2sph) · [sph2cart](sph2cart) · [charpoly](charpoly) · [polyvalm](polyvalm) · [trigonometry](trigonometry) · [constants](constants) · [residue](residue)

## Plotting

[plot](plot) · [figure](figure) · [subplot](subplot) · [hold](hold) · [grid](grid) · [title](title) · [xlabel](xlabel) · [ylabel](ylabel) · [legend](legend) · [axis](axis) · [xlim](xlim) · [ylim](ylim) · [semilogx](semilogx) · [gcf](gcf) · [close](close) · [clf](clf) · [ngrid](ngrid) · [tiledlayout](tiledlayout) · [nexttile](nexttile) · [yyaxis](yyaxis) · [text](text) · [xline](xline) · [yline](yline) · [annotation](annotation) · [colororder](colororder) · [lines](lines) · [exportgraphics](exportgraphics) · [semilogy](semilogy) · [loglog](loglog) · [sgtitle](sgtitle) · [saveas](saveas) · [print](print) · [findobj](findobj) · [axes](axes) · [xticks](xticks) · [line](line) · [hggroup](hggroup) · [rotate3d](rotate3d) · [dataTipTextRow](dataTipTextRow) · [cla](cla)

## Symbolic

[syms](syms) · [sym](sym) · [laplace](laplace) · [ilaplace](ilaplace) · [simplify](simplify) · [expand](expand) · [factor](factor) · [partfrac](partfrac) · [numden](numden) · [sym2poly](sym2poly) · [subs](subs) · [int](int) · [limit](limit) · [solve](solve) · [double](double) · [matlabFunction](matlabFunction) · [fplot](fplot) · [jacobian](jacobian) · [hessian](hessian) · [symsum](symsum) · [coeffs](coeffs) · [vpasolve](vpasolve) · [piecewise](piecewise) · [assume](assume) · [equationsToMatrix](equationsToMatrix) · [fourier](fourier) · [kroneckerDelta](kroneckerDelta) · [taylor](taylor) · [collect](collect) · [combine](combine) · [rewrite](rewrite) · [poly2sym](poly2sym) · [str2sym](str2sym) · [symvar](symvar) · [vpa](vpa) · [latex](latex) · [pretty](pretty) · [isAlways](isAlways) · [lhs](lhs) · [rhs](rhs) · [ifourier](ifourier) · [laplacian](laplacian) · [curl](curl) · [divergence](divergence) · [heaviside](heaviside) · [dirac](dirac)

## Text

[disp](disp) · [fprintf](fprintf) · [sprintf](sprintf) · [num2str](num2str) · [mat2str](mat2str) · [int2str](int2str) · [splitlines](splitlines)

## Session

[clc](clc) · [clear](clear) · [tic](tic) · [toc](toc) · [format](format) · [fullfile](fullfile) · [fileparts](fileparts)

## Statistics

[var](var) · [mode](mode) · [cov](cov) · [corrcoef](corrcoef) · [prctile](prctile) · [quantile](quantile) · [skewness](skewness) · [kurtosis](kurtosis) · [movmean](movmean) · [movmedian](movmedian) · [smoothdata](smoothdata) · [detrend](detrend) · [normpdf](normpdf) · [normcdf](normcdf) · [norminv](norminv) · [ttest](ttest) · [regress](regress) · [randi](randi) · [randperm](randperm) · [rng](rng) · [range](range) · [rms](rms) · [bounds](bounds) · [vecnorm](vecnorm) · [normalize](normalize) · [rescale](rescale) · [movstd](movstd) · [zscore](zscore) · [iqr](iqr) · [mad](mad) · [binopdf](binopdf) · [mvnrnd](mvnrnd) · [pca](pca) · [inpolygon](inpolygon) · [polyarea](polyarea) · [makedist](makedist) · [pdf](pdf) · [cdf](cdf) · [icdf](icdf) · [random](random) · [cvpartition](cvpartition) · [training](training) · [test](test) · [std](std) · [median](median) · [movmin](movmin) · [movmax](movmax) · [movsum](movsum) · [rssq](rssq) · [geomean](geomean) · [harmmean](harmmean) · [isoutlier](isoutlier) · [rmoutliers](rmoutliers) · [distributions](distributions) · [histcounts](histcounts) · [discretize](discretize) · [randsample](randsample) · [corr](corr) · [ttest2](ttest2) · [pdist](pdist) · [pdist2](pdist2) · [squareform](squareform)

## Linear algebra

[svd](svd) · [qr](qr) · [lu](lu) · [chol](chol) · [pinv](pinv) · [null](null) · [orth](orth) · [expm](expm) · [logm](logm) · [sqrtm](sqrtm) · [cross](cross) · [dot](dot) · [cond](cond) · [triu](triu) · [tril](tril) · [circshift](circshift) · [sub2ind](sub2ind) · [ind2sub](ind2sub) · [normest](normest) · [rref](rref) · [schur](schur) · [issymmetric](issymmetric) · [pagemtimes](pagemtimes) · [kron](kron) · [norm](norm) · [rank](rank) · [trace](trace) · [diag](diag) · [compan](compan) · [vander](vander) · [rcond](rcond) · [linsolve](linsolve) · [sylvester](sylvester) · [hess](hess)

## Strings

[strsplit](strsplit) · [strjoin](strjoin) · [strtrim](strtrim) · [strrep](strrep) · [regexp](regexp) · [regexpi](regexpi) · [regexprep](regexprep) · [contains](contains) · [startsWith](startsWith) · [endsWith](endsWith) · [split](split) · [join](join) · [upper](upper) · [lower](lower) · [pad](pad) · [strfind](strfind) · [strncmp](strncmp) · [strncmpi](strncmpi) · [blanks](blanks) · [deblank](deblank) · [isspace](isspace) · [isletter](isletter) · [isstrprop](isstrprop) · [strtok](strtok) · [strvcat](strvcat) · [string](string) · [strlength](strlength) · [isstring](isstring) · [replace](replace) · [erase](erase) · [extractAfter](extractAfter) · [extractBefore](extractBefore) · [extractBetween](extractBetween) · [strip](strip) · [count](count) · [compose](compose) · [sscanf](sscanf) · [validatestring](validatestring) · [ismissing](ismissing) · [rmmissing](rmmissing) · [fillmissing](fillmissing) · [cellstr](cellstr) · [strings](strings) · [strcmp](strcmp) · [strcmpi](strcmpi) · [strcat](strcat) · [str2double](str2double) · [str2num](str2num) · [ischar](ischar) · [reverse](reverse) · [insertAfter](insertAfter) · [insertBefore](insertBefore) · [eraseBetween](eraseBetween) · [replaceBetween](replaceBetween)

## Cells and structs

[cellfun](cellfun) · [arrayfun](arrayfun) · [cell2mat](cell2mat) · [struct2cell](struct2cell) · [cell2struct](cell2struct) · [isfield](isfield) · [rmfield](rmfield) · [orderfields](orderfields) · [getfield](getfield) · [setfield](setfield) · [iscellstr](iscellstr) · [deal](deal) · [isequal](isequal) · [isequaln](isequaln) · [ismember](ismember) · [struct2table](struct2table) · [union](union) · [intersect](intersect) · [setdiff](setdiff) · [setxor](setxor) · [struct](struct) · [fieldnames](fieldnames) · [cell](cell) · [num2cell](num2cell) · [iscell](iscell) · [isstruct](isstruct)

## Data files

[readmatrix](readmatrix) · [writematrix](writematrix) · [readtable](readtable) · [writetable](writetable) · [table](table) · [fopen](fopen) · [fclose](fclose) · [fgetl](fgetl) · [fileread](fileread) · [textscan](textscan) · [jsondecode](jsondecode) · [jsonencode](jsonencode) · [save](save) · [load](load) · [csvread](csvread) · [csvwrite](csvwrite) · [dlmread](dlmread) · [dlmwrite](dlmwrite) · [xlsread](xlsread) · [xlswrite](xlswrite) · [sheetnames](sheetnames) · [array2table](array2table) · [table2array](table2array) · [height](height) · [width](width) · [istable](istable) · [fgets](fgets) · [feof](feof) · [frewind](frewind) · [ftell](ftell) · [fseek](fseek) · [fscanf](fscanf) · [fread](fread) · [fwrite](fwrite)

## Signal processing

[filtfilt](filtfilt) · [fir1](fir1) · [pwelch](pwelch) · [hann](hann) · [xcorr](xcorr) · [resample](resample) · [fft](fft) · [ifft](ifft) · [filter](filter) · [freqz](freqz) · [findpeaks](findpeaks) · [butter](butter) · [cheby1](cheby1) · [ellip](ellip) · [hamming](hamming) · [blackman](blackman) · [hanning](hanning) · [kaiser](kaiser) · [rectwin](rectwin) · [triang](triang) · [bartlett](bartlett) · [window](window) · [fir2](fir2) · [designfilt](designfilt) · [periodogram](periodogram) · [spectrogram](spectrogram) · [decimate](decimate) · [impz](impz) · [grpdelay](grpdelay) · [square](square) · [chirp](chirp) · [unwrap](unwrap) · [lowpass](lowpass) · [highpass](highpass) · [bandpass](bandpass) · [bandstop](bandstop) · [deconv](deconv) · [windows](windows) · [fftshift](fftshift) · [ifftshift](ifftshift) · [downsample](downsample) · [upsample](upsample) · [medfilt1](medfilt1) · [cconv](cconv) · [sinc](sinc) · [sawtooth](sawtooth) · [dct](dct) · [idct](idct) · [tf2zp](tf2zp) · [zp2tf](zp2tf)

## Audio

[audioread](audioread) · [audiowrite](audiowrite) · [audioinfo](audioinfo) · [sound](sound) · [soundsc](soundsc) · [audioplayer](audioplayer) · [play](play) · [playblocking](playblocking) · [stop](stop) · [isplaying](isplaying)

## Fitting and optimisation

[fit](fit) · [lsqcurvefit](lsqcurvefit) · [fsolve](fsolve) · [fmincon](fmincon) · [linprog](linprog) · [integral](integral) · [spline](spline) · [interp1](interp1) · [trapz](trapz) · [ode45](ode45) · [fzero](fzero) · [fminsearch](fminsearch) · [optimoptions](optimoptions) · [fminunc](fminunc) · [lsqnonlin](lsqnonlin) · [intlinprog](intlinprog) · [quadprog](quadprog) · [quadgk](quadgk) · [integral2](integral2) · [polyder](polyder) · [polyint](polyint) · [pchip](pchip) · [ppval](ppval) · [interp2](interp2) · [griddata](griddata) · [coeffvalues](coeffvalues) · [coeffnames](coeffnames) · [confint](confint) · [optimplotfval](optimplotfval) · [polyfit](polyfit) · [odeset](odeset) · [ode15s](ode15s) · [optimset](optimset) · [fminbnd](fminbnd) · [lsqnonneg](lsqnonneg) · [optimget](optimget) · [mkpp](mkpp) · [unmkpp](unmkpp) · [makima](makima)

## System

[who](who) · [whos](whos) · [dir](dir) · [exist](exist) · [datestr](datestr) · [nchoosek](nchoosek) · [dec2bin](dec2bin) · [cd](cd) · [pwd](pwd) · [addpath](addpath) · [help](help) · [which](which) · [ls](ls) · [delete](delete) · [copyfile](copyfile) · [movefile](movefile) · [mkdir](mkdir) · [rmdir](rmdir) · [system](system) · [getenv](getenv) · [setenv](setenv) · [computer](computer) · [ispc](ispc) · [ismac](ismac) · [isunix](isunix) · [pause](pause) · [clock](clock) · [now](now) · [date](date) · [datenum](datenum) · [datevec](datevec) · [bin2dec](bin2dec) · [dec2hex](dec2hex) · [hex2dec](hex2dec) · [dec2base](dec2base) · [base2dec](base2dec) · [genpath](genpath) · [path](path) · [pathsep](pathsep) · [filesep](filesep) · [tempdir](tempdir) · [tempname](tempname) · [matlabroot](matlabroot) · [version](version) · [ver](ver) · [run](run) · [mfilename](mfilename) · [open](open) · [edit](edit) · [isMATLABReleaseOlderThan](isMATLABReleaseOlderThan)

## Language

[eval](eval) · [evalin](evalin) · [feval](feval) · [str2func](str2func) · [func2str](func2str) · [nargin](nargin) · [validateattributes](validateattributes) · [nargout](nargout) · [assignin](assignin) · [lastwarn](lastwarn) · [getReport](getReport) · [arguments](arguments) · [narginchk](narginchk) · [inputname](inputname) · [error](error) · [warning](warning) · [class](class) · [operators](operators) · [MException](MException) · [throw](throw) · [rethrow](rethrow) · [assert](assert) · [evalc](evalc)

## Input parsing

[inputParser](inputParser) · [addRequired](addRequired) · [addOptional](addOptional) · [addParameter](addParameter) · [parse](parse) · [validators](validators)

## Maps

[containers](containers) · [isKey](isKey) · [keys](keys) · [values](values) · [remove](remove)

## Matrix equations

[lyap](lyap) · [dlyap](dlyap) · [care](care) · [dare](dare) · [dlqr](dlqr) · [balreal](balreal) · [icare](icare) · [idare](idare)

## Plot types

[scatter](scatter) · [errorbar](errorbar) · [bar](bar) · [area](area) · [fill](fill) · [patch](patch) · [pie](pie) · [contour](contour) · [contourf](contourf) · [quiver](quiver) · [histogram](histogram) · [stem](stem) · [stairs](stairs) · [spy](spy) · [rectangle](rectangle) · [streamslice](streamslice) · [fcontour](fcontour) · [fimplicit](fimplicit) · [animatedline](animatedline)

## 3-D plots

[plot3](plot3) · [scatter3](scatter3) · [surf](surf) · [mesh](mesh) · [quiver3](quiver3) · [view](view) · [zlabel](zlabel) · [zlim](zlim) · [meshgrid](meshgrid) · [peaks](peaks) · [shading](shading) · [fsurf](fsurf) · [contour3](contour3) · [stem3](stem3) · [trisurf](trisurf) · [sphere](sphere)

## Images and colour

[imagesc](imagesc) · [image](image) · [imshow](imshow) · [colormap](colormap) · [colorbar](colorbar) · [caxis](caxis) · [imread](imread) · [imwrite](imwrite) · [imcrop](imcrop) · [imresize](imresize) · [imbinarize](imbinarize) · [viscircles](viscircles) · [graythresh](graythresh)

## Numeric types

[int8](int8) · [int16](int16) · [int32](int32) · [int64](int64) · [uint8](uint8) · [uint16](uint16) · [uint32](uint32) · [uint64](uint64) · [single](single) · [logical](logical) · [cast](cast) · [intmax](intmax) · [intmin](intmin) · [flintmax](flintmax) · [realmax](realmax) · [realmin](realmin) · [isinteger](isinteger) · [isfloat](isfloat) · [idivide](idivide) · [bitand](bitand) · [bitor](bitor) · [bitxor](bitxor) · [bitshift](bitshift) · [bitcmp](bitcmp) · [xor](xor) · [typecast](typecast) · [complex](complex) · [isnumeric](isnumeric) · [eps](eps) · [isreal](isreal) · [islogical](islogical) · [bitget](bitget) · [bitset](bitset)

## Tables and dates

[datetime](datetime) · [duration](duration) · [seconds](seconds) · [minutes](minutes) · [hours](hours) · [days](days) · [years](years) · [milliseconds](milliseconds) · [caldays](caldays) · [calmonths](calmonths) · [calyears](calyears) · [year](year) · [month](month) · [day](day) · [hour](hour) · [minute](minute) · [second](second) · [weekday](weekday) · [between](between) · [dateshift](dateshift) · [isbetween](isbetween) · [isdatetime](isdatetime) · [isduration](isduration) · [istimetable](istimetable) · [timetable](timetable) · [array2timetable](array2timetable) · [table2timetable](table2timetable) · [timetable2table](timetable2table) · [timerange](timerange) · [sortrows](sortrows) · [head](head) · [tail](tail) · [summary](summary) · [removevars](removevars) · [addvars](addvars) · [renamevars](renamevars) · [movevars](movevars) · [innerjoin](innerjoin) · [outerjoin](outerjoin) · [findgroups](findgroups) · [splitapply](splitapply) · [groupsummary](groupsummary) · [varfun](varfun) · [rowfun](rowfun) · [table2cell](table2cell) · [cell2table](cell2table) · [table2struct](table2struct) · [fitlm](fitlm) · [predict](predict) · [retime](retime) · [isweekend](isweekend) · [ymd](ymd) · [hms](hms) · [eomday](eomday)

## Sparse matrices

[sparse](sparse) · [speye](speye) · [spalloc](spalloc) · [spones](spones) · [sprand](sprand) · [spdiags](spdiags) · [spfun](spfun) · [full](full) · [issparse](issparse) · [nnz](nnz) · [nonzeros](nonzeros) · [nzmax](nzmax) · [pcg](pcg) · [gmres](gmres) · [bicgstab](bicgstab) · [bicg](bicg) · [minres](minres) · [eigs](eigs) · [svds](svds)

## Dialogs and input

[uigetfile](uigetfile) · [uiputfile](uiputfile) · [uigetdir](uigetdir) · [inputdlg](inputdlg) · [questdlg](questdlg) · [listdlg](listdlg) · [msgbox](msgbox) · [errordlg](errordlg) · [warndlg](warndlg) · [helpdlg](helpdlg) · [waitbar](waitbar) · [ginput](ginput) · [input](input) · [keyboard](keyboard)

## Categorical arrays

[categorical](categorical) · [categories](categories) · [countcats](countcats)

## Classes

[properties](properties) · [methods](methods) · [ismethod](ismethod) · [isprop](isprop) · [isvalid](isvalid) · [isobject](isobject) · [addlistener](addlistener) · [notify](notify) · [copy](copy) · [isa](isa)

## Special functions

[factorial](factorial) · [primes](primes) · [isprime](isprime) · [gcd](gcd) · [lcm](lcm) · [erf](erf) · [erfc](erfc) · [erfinv](erfinv) · [erfcinv](erfcinv) · [gamma](gamma) · [gammaln](gammaln) · [beta](beta) · [betaln](betaln) · [nthroot](nthroot)

## Guides

[Enter a plant and see its response](enter_a_plant) · [Read the stability margins](read_the_margins) · [Tune a PID controller](tune_a_pid) · [Build and run a block diagram](build_a_diagram) · [Get a figure into a report](export_a_figure) · [s, the Laplace variable](s) · [MATLAB and Python at the prompt](python) · [Not in Evans](not_in_evans) · [Classes](classdef)
