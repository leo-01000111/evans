# Not in Evans

MATLAB functions Evans does not have yet, so that an "Unrecognized function or variable" for one of them is known not to be a typo.

## What this list is

Typing one of these names gives the usual error with a sentence added saying so. Nothing here is a promise: the roadmap in the repository says what is planned and what is deliberately left out. Names are as MATLAB spells them.

## Arrays and indexing

`rosser`, `swapbytes`, `celldisp`, `cellplot`, `cplxpair`, `createArray`, `paddata`, `resize`, `trimdata`, `isregular`, `dictionary`, `ischange`, `islocalmax`, `islocalmin`

## Sparse and iterative solvers

`lsqr`, `ilu`, `ichol`, `qmr`, `treelayout`, `treeplot`, `gplot`, `symmlq`, `cgs`

## Linear algebra

`givens`, `qz`, `balance`, `polyeig`, `condeig`, `cholupdate`, `funm`, `gsvd`, `ldl`, `lscov`, `ordeig`, `ordschur`, `rsf2csf`, `pagesvd`

## Maths and numerics

`rats`, `ellipj`, `primefactors`, `lsqlin`, `ga`, `patternsearch`, `particleswarm`, `simulannealbnd`, `interp3`, `interpn`, `griddatan`, `boundary`, `dsearchn`, `fminimax`, `fgoalattain`, `fseminf`, `optimvar`, `optimproblem`, `fcn2optimexpr`, `quadv`

## Differential equations

`ode15i`, `odeget`, `dde23`, `ddesd`, `ode78`, `ode89`, `decic`, `odextend`, `ddensd`

## Strings

`textwrap`, `num2hex`, `hex2num`, `strread`, `textread`, `extract`, `digitsPattern`, `lettersPattern`, `wildcardPattern`

## Tables, dates and categories

`calendar`, `stack`, `unstack`, `grouptransform`, `synchronize`, `weeknum`, `splitvars`, `mergevars`, `standardizeMissing`, `filloutliers`, `calendarDuration`, `exceltime`, `juliandate`, `tzoffset`, `convertvars`, `groupfilter`, `groupcounts`, `inner2outer`, `rows2vars`, `pivot`, `vartype`

## Language and functions

`nargchk`, `lasterr`, `onCleanup`, `genvarname`, `mlock`, `munlock`, `rehash`, `pcode`, `mex`, `memoize`, `isargout`, `metaclass`, `isjava`, `javaObject`, `pyrun`, `pyenv`, `import`, `functions`, `lasterror`, `superiorto`, `substr`, `isenum`, `addCause`, `subsref`, `subsasgn`, `substruct`, `dbstack`, `dbstop`, `localfunctions`

## Files, dialogs and hardware

`imfinfo`, `importdata`, `readcell`, `writecell`, `readvars`, `websave`, `webread`, `urlread`, `unzip`, `zip`, `gzip`, `gunzip`, `tar`, `untar`, `matfile`, `xmlread`, `xmlwrite`, `uiwait`, `uiresume`, `menu`, `uifigure`, `uicontrol`, `uimenu`, `uitable`, `uipanel`, `serialport`, `serialportlist`, `tcpclient`, `udpport`, `bluetooth`, `i2c`, `spi`, `arduino`, `audiorecorder`, `VideoWriter`, `VideoReader`, `audiodevinfo`, `readstruct`, `writestruct`

## Plotting

`gco`, `polarplot`, `polaraxes`, `compass`, `feather`, `rose`, `pareto`, `ribbon`, `slice`, `isosurface`, `getframe`, `movie`, `refresh`, `camorbit`, `campos`, `camtarget`, `zoom`, `pan`, `datacursormode`, `linkprop`, `copyobj`, `scatterhistogram`, `heatmap`, `wordcloud`, `geoplot`, `geobubble`, `plotmatrix`, `plotyy`, `ezplot`, `bar3`, `bar3h`, `align`, `boxchart`, `bubblechart`, `bubblechart3`, `clabel`, `colorcube`, `contourc`, `copygraphics`, `exportapp`, `fontname`, `fontsize`, `frame2im`, `im2frame`, `gtext`, `meshz`, `pie3`, `polar`, `polarhistogram`, `polarscatter`, `rlim`, `thetalim`, `prism`, `rgbplot`, `rotate`, `smooth3`, `stackedplot`, `surfl`, `surfnorm`, `surf2patch`, `swarmchart`, `tetramesh`, `theme`, `xscale`, `yscale`, `xtickformat`, `ytickformat`, `ind2rgb`, `rgb2ind`, `refline`, `lsline`, `refcurve`, `gscatter`, `savefig`, `openfig`, `hgsave`, `cdfplot`

## Images

`edge`, `fspecial`, `histeq`, `imabsdiff`, `imadd`, `im2uint8`, `imfilter`, `imhist`, `imrotate`, `mat2gray`, `mean2`, `medfilt2`, `std2`, `corr2`

## Graphs, geometry and clustering

`graph`, `digraph`, `shortestpath`, `conncomp`, `minspantree`, `voronoi`, `polyshape`, `rectint`, `knnsearch`, `kmeans`, `linkage`, `cluster`, `dbscan`

## Statistics and distributions

`histfit`, `ksdensity`, `ecdf`, `anova1`, `anovan`, `kstest`, `lillietest`, `chi2gof`, `ranksum`, `signrank`, `fitglm`, `stepwiselm`, `fitnlm`, `fitctree`, `fitcsvm`, `fitcknn`, `crossval`, `factoran`, `mvncdf`, `movmad`, `movfun`, `anova2`, `bootstrp`, `boxplot`, `clusterdata`, `cmdscale`, `crosstab`, `datasample`, `dendrogram`, `dummyvar`, `fitdist`, `friedman`, `glmfit`, `glmval`, `grpstats`, `haltonset`, `hist3`, `jackknife`, `jbtest`, `kruskalwallis`, `kstest2`, `lasso`, `lhsdesign`, `mahal`, `mle`, `nlinfit`, `nlparci`, `nlpredci`, `normplot`, `partialcorr`, `probplot`, `qqplot`, `ridge`, `robustfit`, `signtest`, `silhouette`, `sobolset`, `tabulate`, `trimmean`, `vartest`, `vartest2`, `ztest`

## Curve fitting

`cfit`, `csape`, `csaps`, `spapi`, `spaps`, `excludedata`, `fittype`, `fitoptions`, `fnder`, `fnint`, `fnplt`, `fnval`, `smooth`

## Signal processing

`snr`, `sinad`, `thd`, `envelope`, `sgolay`, `sgolayfilt`, `buttord`, `cheb1ord`, `ellipord`, `besself`, `firls`, `firpm`, `remez`, `kaiserord`, `tf2sos`, `sos2tf`, `zp2sos`, `sos2zp`, `freqs`, `invfreqz`, `invfreqs`, `lpc`, `levinson`, `gauspuls`, `pulstran`, `stft`, `istft`, `cwt`, `dwt`, `idwt`, `wavedec`, `waverec`, `pspectrum`, `bandpower`, `bilinear`, `buffer`, `buttap`, `cceps`, `cheb1ap`, `chirpz`, `convmtx`, `cpsd`, `czt`, `demod`, `diric`, `enbw`, `filtic`, `filtord`, `fvtool`, `fwht`, `gmonopuls`, `goertzel`, `impinvar`, `latc2tf`, `lp2bp`, `lp2bs`, `lp2hp`, `lp2lp`, `meanfreq`, `medfreq`, `modulate`, `mscohere`, `obw`, `overshoot`, `pburg`, `peak2rms`, `phasez`, `polyscale`, `polystab`, `pulsewidth`, `rceps`, `risetime`, `settlingtime`, `sosfilt`, `stepz`, `taylorwin`, `tfestimate`, `upfirdn`, `vco`, `wvtool`, `zplane`, `cheb2ord`, `xcov`, `arburg`, `stmcb`, `dftmtx`, `bitrevorder`, `findchangepts`, `quadv`

## Control and identification

`tfest`, `arx`, `armax`, `oe`, `bj`, `n4sid`, `ssest`, `iddata`, `idtf`, `idss`, `idpoly`, `procest`, `compare`, `resid`, `pem`, `impulseest`, `spa`, `etfe`, `systune`, `hinfsyn`, `mixsyn`, `loopsyn`, `ncfsyn`, `musyn`, `robuststab`, `wcgain`, `ucover`, `mpc`, `mpcmove`, `linmod`, `dlinmod`, `findop`, `operspec`, `frd`, `fitfrd`, `iopzplot`, `dsort`, `esort`, `ssbal`, `prescale`, `rss`, `drss`, `lqry`, `lqrd`, `kalmd`, `sminreal`, `modred`, `stabsep`, `ctrbf`, `obsvf`, `ismimo`, `getdelay`, `totaldelay`, `absorbDelay`, `thiran`, `pidstd`, `pidtool`, `getIOTransfer`, `getLoopTransfer`, `chgTimeUnit`, `getoptions`, `setoptions`, `hasdelay`, `lft`, `lqg`, `lqgreg`, `ss2zp`, `sumblk`, `zp2ss`, `chgFreqUnit`, `idfrd`, `looptune`, `realp`, `genss`, `balredOptions`, `freqsep`, `spectralfact`, `xperm`, `delay2z`, `delayss`, `setDelayModel`, `passiveplot`, `getPassiveIndex`, `isPassive`, `getSectorIndex`, `diskmargin`, `pid2`, `pidstd2`, `make1DOF`, `make2DOF`, `getComponents`, `pidstddata`, `hsvplot`, `iopzmap`, `loopsens`, `dtmf`

## Control and identification

`tfest`, `dss`, `mktf`, `printsys`, `modalreal`, `bdschur`, `ltiblock`, `ureal`, `loopmargin`, `getGainCrossover`, `sectorplot`, `sampleBlock`, `evalSurf`, `frdata`, `getDelayModel`, `matchComplex`, `gcare`, `gdare`, `lyapchol`, `dlyapchol`, `h2syn`, `hinfstruct`, `normhinf`, `sparss`, `mechss`

## Symbolic

`dsolve`, `ztrans`, `iztrans`, `digits`, `horner`, `isolate`, `potential`, `jordan`, `eigenvals`, `eigenvects`, `minpoly`, `odeToVectorField`, `daeFunction`, `sinint`, `cosint`, `lambertw`, `zeta`, `hypergeom`, `meijerG`, `symfun`, `texlabel`, `symunit`, `unitConvert`, `whittakerW`, `argnames`, `ccode`, `eliminate`, `factorIntegerPower`, `finverse`, `formula`, `fortran`, `funcs`, `massMatrixForm`, `quorem`, `reduceDifferentialOrder`, `resultant`, `simplifyFraction`, `subexpr`, `vectorPotential`, `vpaintegral`, `colspace`

## Symbolic functions

Not a function but a missing form: `syms y(t)` and `f(x) = x^2` make symbolic functions in MATLAB, and `dsolve` needs them. In Evans write `f = x^2`, and `subs(f, x, 3)` for its value at 3.

## Simulink

`slbuild`, `replace_block`, `sldebug`, `simset`, `simget`, `sltest`, `slproject`, `gcb`, `trim`

## System and environment

`license`, `usejava`, `ispref`, `getpref`, `setpref`, `addpref`, `rmpref`, `prefdir`, `userpath`, `winopen`, `type`, `lookfor`, `helpwin`, `demo`, `web`, `profile`, `profsave`, `checkcode`, `publish`, `diary`, `echo`, `bench`, `memory`, `gpuArray`, `gather`, `parpool`, `parfeval`, `batch`, `gcp`, `distributed`, `codistributed`, `datastore`, `mapreduce`, `codegen`, `loadlibrary`, `calllib`, `actxserver`, `dos`, `unix`, `perl`, `ftp`, `sendmail`

## See also

[MATLAB and Python at the prompt](python) · [index](index)
