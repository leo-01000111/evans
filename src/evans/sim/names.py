"""
Other names of a block: Simulink's, where Evans's differs, and the word for
one of its settings. ``add_block`` accepts the first kind; the block search
finds both.
"""

from __future__ import annotations

#: Simulink's library names, without spaces and in lower case.
BLOCK_NAMES: dict[str, str] = {
    "transferfcn": "TransferFcn",
    "transferfunction": "TransferFcn",
    "statespace": "StateSpace",
    "zeropole": "ZeroPole",
    "pidcontroller": "PID",
    "discretepidcontroller": "DiscretePID",
    "discretetransferfcn": "DiscreteTF",
    "discretestatespace": "DiscreteSS",
    "zeroorderhold": "ZeroOrderHold",
    "sinewave": "Sine",
    "pulsegenerator": "Pulse",
    "bandlimitedwhitenoise": "Noise",
    "randomnumber": "Noise",
    "transportdelay": "TransportDelay",
    "1dlookuptable": "Lookup1D",
    "1-dlookuptable": "Lookup1D",
    "lookuptable": "Lookup1D",
    "2dlookuptable": "Lookup2D",
    "2-dlookuptable": "Lookup2D",
    "nlookuptable": "Lookup1D",
    "deadzone": "DeadZone",
    "ratelimiter": "RateLimiter",
    "coulombandviscousfriction": "CoulombFriction",
    "coulombviscousfriction": "CoulombFriction",
    "chirpsignal": "Chirp",
    "mathfunction": "MathFunction",
    "trigonometricfunction": "Trig",
    "minmax": "MinMax",
    "add": "Sum",
    "subtract": "Sum",
    "sumofelements": "Sum",
    "divide": "Product",
    "toworkspace": "ToWorkspace",
    "fromworkspace": "FromWorkspace",
    "stopsimulation": "StopSimulation",
    "in1": "Inport",
    "out1": "Outport",
    "subsystem": "Subsystem",
    "matlabfunction": "MATLABFunction",
    "fcn": "Fcn",
    "relationaloperator": "RelationalOperator",
    "logicaloperator": "LogicalOperator",
    "comparetoconstant": "CompareToConstant",
    "comparetozero": "CompareToZero",
    "bitwiseoperator": "BitwiseOperator",
    "discretetimeintegrator": "DiscreteIntegrator",
    "discretefirfilter": "DiscreteFIR",
    "discretefilter": "DiscreteFilter",
    "repeatingsequence": "RepeatingSequence",
    "signalbuilder": "SignalBuilder",
    "counterlimited": "Counter",
    "counterfreerunning": "Counter",
    "datastoreread": "DataStoreRead",
    "datastorewrite": "DataStoreWrite",
    "datastorememory": "DataStoreMemory",
    "xygraph": "XYGraph",
    "prelookup": "Prelookup",
    "enable": "Enable",
    "trigger": "Trigger",
    "goto": "Goto",
    "from": "From",
    "ifactionsubsystem": "Subsystem",
    "enabledsubsystem": "Subsystem",
    "triggeredsubsystem": "Subsystem",
}

#: Words for one setting of a block, for the search only.
_SETTING_WORDS: dict[str, tuple[str, ...]] = {
    "MathFunction": ("sqrt", "square root", "exp", "log", "reciprocal"),
    "Trig": ("sin", "cos", "tan", "atan2"),
}


def _plain(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def search_words(type_name: str) -> tuple[str, ...]:
    """What else finds ``type_name``, letters and digits only."""
    return tuple(_plain(w) for w in (
        *(name for name, kind in BLOCK_NAMES.items() if kind == type_name),
        *_SETTING_WORDS.get(type_name, ())))


def called(type_name: str, query: str) -> float:
    """
    How well one of the block's other names fits what was typed, whatever
    its spaces and hyphens, on the scale of the search: 0 when none does,
    more when the name starts with it. One letter is too little to go by.
    """
    key = _plain(query)
    if len(key) < 2:
        return 0.0
    return max((len(key) * (3.0 if word.startswith(key) else 2.0)
                for word in search_words(type_name) if key in word),
               default=0.0)
