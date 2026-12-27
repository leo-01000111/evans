"""
A Simulink model: blocks, connections, and the ``.evx`` file format.
====================================================================
Deliberately separate from :class:`evans.core.model.Model`, which is the
single-port LTI graph the analysis half uses. A simulation block has several
typed ports and need not be linear, so it needs its own container —
:mod:`evans.sim.linearize` is the bridge between the two.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .block import Block, BlockError, create
from .scripts import ModelScript, rebase

FORMAT = "evans-model"
#: What the same format was called before the program was renamed (0.9).
#: Read, never written, so older .fmdl files keep opening.
LEGACY_FORMATS = ("fake" "matlab-model",)
VERSION = 1

#: The model file's extension. It used to be ``.fmdl`` (from the old name);
#: those files hold the same JSON and keep opening for good.
SUFFIX = ".evx"
LEGACY_SUFFIX = ".fmdl"
#: Every extension a model file may have, the preferred one first.
SUFFIXES = (SUFFIX, LEGACY_SUFFIX)


def is_model_file(path: str | Path) -> bool:
    """Whether ``path`` names a model file, new or old extension."""
    return Path(path).suffix.lower() in SUFFIXES


def find_model_file(folder: str | Path, name: str) -> Path | None:
    """``name.evx`` in ``folder``, else ``name.fmdl``, else ``None``."""
    for suffix in SUFFIXES:
        path = Path(folder) / f"{name}{suffix}"
        if path.is_file():
            return path
    return None


def preferred_file(path: str | Path) -> Path:
    """
    The file to open for ``path``: an old ``name.fmdl`` that has a
    ``name.evx`` beside it, at least as new (or the ``.fmdl`` is gone),
    means the ``.evx``, which it was saved as. Anything else is ``path``.
    """
    path = Path(path)
    if path.suffix.lower() != LEGACY_SUFFIX:
        return path
    new = path.with_suffix(SUFFIX)
    try:
        new_time = new.stat().st_mtime
    except OSError:
        return path
    try:
        old_time = path.stat().st_mtime
    except OSError:
        return new
    return new if new_time >= old_time else path

#: A model's run settings, as Simulink names them, and their defaults.
#: ``MaxStep`` 0 means automatic; a fixed-step solver needs a positive one.
DEFAULT_SETTINGS: dict[str, Any] = {
    "StopTime": 10.0,
    "Solver": "ode45",
    "MaxStep": 0.0,
    "RelTol": 1e-6,
    "AbsTol": 1e-9,
}


#: The keys this version reads, by where they sit in the file. Any other key
#: is what a later 1.x added: it is kept and written back, so that saving the
#: model here does not throw it away. A block *parameter* this version does
#: not know is different: it could change what the model computes, so the
#: file is refused.
_MODEL_KEYS = frozenset({"format", "version", "name", "settings", "blocks",
                         "connections", "annotations", "signal_names",
                         "scripts"})
_BLOCK_KEYS = frozenset({"id", "type", "params", "x", "y", "rotation",
                         "flip"})
_WIRE_KEYS = frozenset({"src", "dst", "bend"})


def unknown_block_keys(entry: dict[str, Any]) -> dict[str, Any]:
    """The keys of a saved block entry that this version does not read."""
    return {k: v for k, v in entry.items() if k not in _BLOCK_KEYS}


def unknown_wire_keys(entry: dict[str, Any]) -> dict[str, Any]:
    """The keys of a saved connection that this version does not read."""
    return {k: v for k, v in entry.items() if k not in _WIRE_KEYS}


@dataclass(frozen=True)
class PortRef:
    """One end of a wire: a block and one of its ports, by name."""
    block: str
    port: str

    def __str__(self) -> str:
        return f"{self.block}.{self.port}"


@dataclass(frozen=True)
class Connection:
    """A wire from an output port to an input port."""
    src: PortRef
    dst: PortRef
    #: Keys of its file entry that a later version wrote.
    extra: dict[str, Any] = field(default_factory=dict, compare=False,
                                  repr=False)

    def __str__(self) -> str:
        return f"{self.src} → {self.dst}"


@dataclass
class BlockPlacement:
    """
    Where a block sits on the canvas, and which way it faces. Ignored by
    the solver.

    ``rotation`` turns the block clockwise in quarter turns (0, 90, 180,
    270); ``flip`` mirrors it left to right first, so its inputs are on the
    right. Together they cover every way Simulink can point a block.
    """
    x: float = 0.0
    y: float = 0.0
    rotation: int = 0
    flip: bool = False


class ModelError(Exception):
    """The model is structurally invalid."""


def _place(entry: dict, key: str) -> float:
    """A saved block's ``x`` or ``y``, which must be a number to draw it at."""
    value = entry.get(key, 0.0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ModelError(f"block {entry.get('id', '?')!r} has {key} = "
                         f"{value!r}, which is not a position")
    return value


class SimModel:
    """
    A block diagram that can be simulated.

    One input port takes at most one wire — fan-*in* is what a ``Sum`` block is
    for, and silently adding two signals together because they happened to
    land on the same port is the kind of thing that costs an afternoon. Fan-out
    is unrestricted: one output may drive any number of inputs.
    """

    def __init__(self, name: str = "untitled") -> None:
        self.name = name
        #: How the model runs: stop time, solver, step, tolerances.
        self.settings: dict[str, Any] = dict(DEFAULT_SETTINGS)
        #: What reading the file had to change, for whoever opened it.
        self.load_warnings: list[str] = []
        self._blocks: dict[str, Block] = {}
        self._placements: dict[str, BlockPlacement] = {}
        self._connections: list[Connection] = []
        #: Text notes on the diagram: ``{"text", "x", "y"}`` each.
        self.annotations: list[dict[str, Any]] = []
        #: Signal names drawn on wires, by source port (``"block.port"``):
        #: every branch of a signal carries its name, as in Simulink.
        self.signal_names: dict[str, str] = {}
        #: Where a wire's bend was dragged to, by ``str(connection)``: the x
        #: of its vertical run (a forward wire), or the y of its return run
        #: (a feedback wire).
        self.bends: dict[str, float] = {}
        #: The ``.m`` files the model runs on open and before each run, in
        #: order (:mod:`.scripts`). Saved only when there are any.
        self.scripts: list[ModelScript] = []
        #: The file the model was loaded from or last saved to; not saved in
        #: it. Script paths are relative to it.
        self.path: Path | None = None
        #: SHA-256 of that file as it was read or written here: what "this
        #: file is trusted" was said about. None while there is no file.
        self.file_digest: str | None = None
        #: Keys a later version wrote, at the top level and in ``settings``.
        #: Blocks and connections carry their own.
        self.extra: dict[str, Any] = {}
        self.extra_settings: dict[str, Any] = {}

    # ── blocks ──────────────────────────────────────────────────

    def add(self, type_name: str, block_id: str | None = None,
            x: float = 0.0, y: float = 0.0, **params: Any) -> Block:
        """Create and add a block, returning it."""
        block_id = block_id or self._unique_id(type_name)
        if block_id in self._blocks:
            raise ModelError(f"duplicate block id {block_id!r}")
        block = create(type_name, block_id, **params)
        self._blocks[block_id] = block
        self._placements[block_id] = BlockPlacement(x, y)
        return block

    def add_block(self, block: Block, x: float = 0.0, y: float = 0.0) -> Block:
        if block.block_id in self._blocks:
            raise ModelError(f"duplicate block id {block.block_id!r}")
        self._blocks[block.block_id] = block
        self._placements[block.block_id] = BlockPlacement(x, y)
        return block

    def replace_block(self, block_id: str, type_name: str) -> None:
        """Put a new block of ``type_name`` where ``block_id`` is, keeping
        its wires: the two must have ports of the same names."""
        self.block(block_id)
        self._blocks[block_id] = create(type_name, block_id)

    def rename(self, old: str, new: str) -> None:
        """Rename a block; its place, wires, signal names and bends follow.
        (A port inside a subsystem: pass the rename to :meth:`set_contents`.)
        """
        block = self.block(old)
        if new == old:
            return
        if not new.strip() or new.startswith("/") or new.endswith("/"):
            raise ModelError(f"{new!r} is not a valid block name")
        if "." in new or "/" in new or "\n" in new:
            raise ModelError(f"{new!r} is not a valid block name: Evans "
                             f"takes no '.', '/' or line break in one")
        if new in self._blocks:
            raise ModelError(f"there is already a block named {new!r}")

        def follow(ref: PortRef) -> PortRef:
            return PortRef(new, ref.port) if ref.block == old else ref

        block.block_id = new
        # Rebuilt, not popped: the order of the blocks stays.
        self._blocks = {new if k == old else k: v
                        for k, v in self._blocks.items()}
        self._placements = {new if k == old else k: v
                            for k, v in self._placements.items()}
        connections, bends = self._connections, self.bends
        self._connections, self.bends = [], {}
        for conn in connections:
            moved = Connection(follow(conn.src), follow(conn.dst), conn.extra)
            self._connections.append(moved)
            if str(conn) in bends:
                self.bends[str(moved)] = bends[str(conn)]
        names, self.signal_names = self.signal_names, {}
        for key, label in names.items():
            head, dot, port = key.partition(".")
            self.signal_names[(new if head == old else head) + dot + port] \
                = label

    # ── port numbers ────────────────────────────────────────────

    def _ports_like(self, block: Block) -> list[Block]:
        return [b for b in self._blocks.values()
                if b.type_name == block.type_name and b is not block]

    def number_port(self, block_id: str) -> None:
        """
        Give a newly made Inport or Outport the lowest free port number, as
        Simulink does. Not for blocks read from a file: those keep theirs.
        """
        block = self.block(block_id)
        if block.type_name not in ("Inport", "Outport"):
            return
        used = {int(b.params["order"]) for b in self._ports_like(block)}
        number = 1
        while number in used:
            number += 1
        block.set_param("order", number)

    def shift_ports(self, block_id: str) -> None:
        """After a port's number was set to a taken one, move the others."""
        block = self.block(block_id)
        others = sorted(self._ports_like(block),
                        key=lambda b: (int(b.params["order"]), b.block_id))
        wanted = int(block.params["order"])
        if wanted not in {int(b.params["order"]) for b in others}:
            return
        others.insert(min(max(wanted - 1, 0), len(others)), block)
        for number, port in enumerate(others, start=1):
            port.set_param("order", number)

    # ── parameters ──────────────────────────────────────────────

    def set_params(self, block_id: str, params: dict[str, Any]) -> None:
        """
        :meth:`Block.set_params`, with the wires following the port numbers:
        a renamed port keeps its wire, a removed one loses it. (A subsystem's
        contents go through :meth:`set_contents`.)
        """
        block = self.block(block_id)
        inputs, outputs = list(block.inputs), list(block.outputs)
        block.set_params(params)
        if block.inputs == inputs and block.outputs == outputs:
            return
        ins = dict(zip(inputs, block.inputs, strict=False))
        outs = dict(zip(outputs, block.outputs, strict=False))

        def follow(ref: PortRef, table: dict) -> PortRef | None:
            if ref.block != block_id:
                return ref
            port = table.get(ref.port)
            return None if port is None else PortRef(block_id, port)

        connections, bends = self._connections, self.bends
        self._connections, self.bends = [], {}
        for conn in connections:
            src, dst = follow(conn.src, outs), follow(conn.dst, ins)
            if src is None or dst is None:
                continue
            new = Connection(src, dst, conn.extra)
            self._connections.append(new)
            if str(conn) in bends:
                self.bends[str(new)] = bends[str(conn)]
        names, self.signal_names = self.signal_names, {}
        for key, label in names.items():
            head, _, port = key.partition(".")
            if not port:
                self.signal_names[key] = label
                continue
            ref = follow(PortRef(head, port), outs)
            if ref is not None:
                self.signal_names[str(ref)] = label

    # ── a subsystem's ports ─────────────────────────────────────

    def port_wiring(self, sub_id: str) -> tuple:
        """What :meth:`set_contents` needs of a subsystem before its edit."""
        sub = self.block(sub_id)
        return (sub.raw_params().get("model"),
                sub.inport_ids(), sub.outport_ids(),
                list(self._connections), dict(self.signal_names),
                dict(self.bends))

    def set_contents(self, sub_id: str, data: dict,
                     wiring: tuple | None = None,
                     renamed: dict[str, str] | None = None) -> None:
        """
        Give a subsystem new contents. Its ports are named after the Inport
        and Outport blocks inside, and renumbering those moves the names, so
        each outer wire is moved to stay on the block it was joined to.
        ``wiring`` (from :meth:`port_wiring`) is the state to follow from,
        when the contents have been written more than once since.
        """
        _data, inports, outports, connections, names, bends = \
            wiring or self.port_wiring(sub_id)
        sub = self.block(sub_id)
        sub.set_param("model", data)
        if renamed:                     # port blocks known by a new name
            inports = {k: renamed.get(v, v) for k, v in inports.items()}
            outports = {k: renamed.get(v, v) for k, v in outports.items()}

        def moved(old: dict, new: dict) -> dict:
            at = {bid: name for name, bid in new.items()}
            out = {name: at.get(bid) for name, bid in old.items()}
            for name, bid in old.items():
                # The port block was replaced by one of the same name.
                if bid not in at and name in new and name not in out.values():
                    out[name] = name
            return out

        ins = moved(inports, sub.inport_ids())
        outs = moved(outports, sub.outport_ids())

        def follow(ref: PortRef, table: dict) -> PortRef | None:
            if ref.block != sub_id or ref.port not in table:
                return ref
            port = table[ref.port]
            return None if port is None else PortRef(sub_id, port)

        self._connections, self.bends = [], {}
        for conn in connections:
            src, dst = follow(conn.src, outs), follow(conn.dst, ins)
            if src is None or dst is None:
                continue
            new = Connection(src, dst, conn.extra)
            self._connections.append(new)
            if str(conn) in bends:
                self.bends[str(new)] = bends[str(conn)]
        self.signal_names = {}
        for key, label in names.items():
            block_id, _, port = key.partition(".")
            ref = follow(PortRef(block_id, port), outs) if port else None
            if ref is not None:
                self.signal_names[str(ref)] = label
            elif not port:
                self.signal_names[key] = label

    def remove(self, block_id: str) -> None:
        """Delete a block and every wire touching it."""
        if block_id not in self._blocks:
            raise ModelError(f"no block {block_id!r}")
        del self._blocks[block_id]
        self._placements.pop(block_id, None)
        for conn in self._connections:
            if block_id in (conn.src.block, conn.dst.block):
                self.bends.pop(str(conn), None)
        self._connections = [
            c for c in self._connections
            if c.src.block != block_id and c.dst.block != block_id
        ]
        self.signal_names = {ref: name for ref, name in
                             self.signal_names.items()
                             if ref.split(".")[0] != block_id}

    def _unique_id(self, type_name: str) -> str:
        i = 1
        while f"{type_name}{i}" in self._blocks:
            i += 1
        return f"{type_name}{i}"

    # ── connections ─────────────────────────────────────────────

    def connect(self, src: str, dst: str) -> Connection:
        """
        Wire ``"block.port"`` to ``"block.port"``.

        The port may be omitted when the block has exactly one of that kind,
        so ``connect("Step1", "Gain1")`` works for the common case.
        """
        src_ref = self._resolve(src, kind="output")
        dst_ref = self._resolve(dst, kind="input")

        existing = self.connection_into(dst_ref)
        if existing is not None:
            raise ModelError(
                f"{dst_ref} already has a wire from {existing.src}. "
                f"An input port takes one signal — use a Sum block to "
                f"combine two."
            )
        conn = Connection(src_ref, dst_ref)
        self._connections.append(conn)
        return conn

    def disconnect(self, conn: Connection) -> None:
        self._connections = [c for c in self._connections if c != conn]
        self.bends.pop(str(conn), None)

    def _resolve(self, spec: str, kind: str) -> PortRef:
        if "." in spec:
            block_id, port = spec.split(".", 1)
        else:
            block_id, port = spec, None

        block = self._blocks.get(block_id)
        if block is None:
            raise ModelError(
                f"no block {block_id!r}. Have: "
                f"{', '.join(sorted(self._blocks)) or '(none)'}"
            )
        ports = block.outputs if kind == "output" else block.inputs
        if port is None:
            if len(ports) != 1:
                raise ModelError(
                    f"{block_id} has {len(ports)} {kind} ports "
                    f"({', '.join(ports) or 'none'}); name one explicitly, "
                    f"e.g. '{block_id}.{ports[0] if ports else 'port'}'"
                )
            port = ports[0]
        elif port not in ports:
            raise ModelError(
                f"{block_id} has no {kind} port {port!r}; "
                f"valid: {', '.join(ports) or '(none)'}"
            )
        return PortRef(block_id, port)

    def connection_into(self, ref: PortRef) -> Connection | None:
        for c in self._connections:
            if c.dst == ref:
                return c
        return None

    def connections_from(self, ref: PortRef) -> list[Connection]:
        return [c for c in self._connections if c.src == ref]

    # ── introspection ───────────────────────────────────────────

    @property
    def blocks(self) -> dict[str, Block]:
        return dict(self._blocks)

    @property
    def connections(self) -> list[Connection]:
        return list(self._connections)

    def block(self, block_id: str) -> Block:
        try:
            return self._blocks[block_id]
        except KeyError:
            raise ModelError(f"no block {block_id!r}") from None

    def placement(self, block_id: str) -> BlockPlacement:
        return self._placements.get(block_id, BlockPlacement())

    def move(self, block_id: str, x: float, y: float) -> None:
        place = self.placement(block_id)
        self._placements[block_id] = BlockPlacement(x, y, place.rotation,
                                                    place.flip)

    def orient(self, block_id: str, rotation: int | None = None,
               flip: bool | None = None) -> None:
        """Turn or mirror a block; the other setting is kept."""
        place = self.placement(block_id)
        if rotation is not None:
            if rotation % 90:
                raise ModelError("a block turns in quarter turns")
            place.rotation = int(rotation) % 360
        if flip is not None:
            place.flip = bool(flip)
        self._placements[block_id] = place

    def blocks_of_type(self, type_name: str) -> list[Block]:
        return [b for b in self._blocks.values() if b.type_name == type_name]

    def unconnected_inputs(self) -> list[PortRef]:
        """Input ports with no wire — they read zero, which is worth a warning."""
        missing = []
        for block in self._blocks.values():
            for port in block.inputs:
                ref = PortRef(block.block_id, port)
                if self.connection_into(ref) is None:
                    missing.append(ref)
        return missing

    def __iter__(self) -> Iterator[Block]:
        return iter(self._blocks.values())

    def __len__(self) -> int:
        return len(self._blocks)

    def __repr__(self) -> str:
        return (f"<SimModel {self.name!r}: {len(self._blocks)} blocks, "
                f"{len(self._connections)} connections>")

    # ── persistence ─────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.extra,
            "format": FORMAT,
            "version": VERSION,
            "name": self.name,
            "settings": {**self.extra_settings, **self.settings},
            "blocks": [self._block_entry(b) for b in self._blocks.values()],
            "connections": [
                {**c.extra, "src": str(c.src), "dst": str(c.dst),
                 **({"bend": self.bends[str(c)]} if str(c) in self.bends
                    else {})}
                for c in self._connections
            ],
            **({"annotations": [dict(a) for a in self.annotations]}
               if self.annotations else {}),
            **({"signal_names": dict(self.signal_names)}
               if self.signal_names else {}),
            **({"scripts": [s.to_entry() for s in self.scripts]}
               if self.scripts else {}),
        }

    def _block_entry(self, b: Block) -> dict[str, Any]:
        place = self.placement(b.block_id)
        entry = {
            **b.file_extra,
            "id": b.block_id,
            "type": b.type_name,
            "params": _jsonable({
                k: v for k, v in b.raw_params().items()
                if k not in b.later_params or v != b.later_params[k]}),
            "x": place.x,
            "y": place.y,
        }
        # Only when not the default, so an unturned model reads as before.
        if place.rotation:
            entry["rotation"] = place.rotation
        if place.flip:
            entry["flip"] = True
        return entry

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SimModel:
        if data.get("format") not in (FORMAT, *LEGACY_FORMATS):
            raise ModelError(
                f"not an Evans model file (format={data.get('format')!r})")
        if data.get("version", 1) > VERSION:
            raise ModelError(
                f"model was written by a newer version "
                f"(file format {data['version']}, this build reads {VERSION})")

        model = cls(data.get("name", "untitled"))
        model.extra = {k: v for k, v in data.items() if k not in _MODEL_KEYS}
        for key, value in (data.get("settings") or {}).items():
            if key in DEFAULT_SETTINGS:
                model.settings[key] = value
            else:
                model.extra_settings[key] = value
        for entry in data.get("blocks", []):
            try:
                model.add(entry["type"], entry["id"],
                          x=_place(entry, "x"), y=_place(entry, "y"),
                          **entry.get("params", {}))
                model.block(entry["id"]).file_extra.update(
                    unknown_block_keys(entry))
                if entry.get("rotation") or entry.get("flip"):
                    model.orient(entry["id"], int(entry.get("rotation", 0)),
                                 bool(entry.get("flip", False)))
            except (BlockError, KeyError) as exc:
                raise ModelError(
                    f"could not load block {entry.get('id', '?')!r} "
                    f"of type {entry.get('type', '?')!r}: {exc}"
                ) from exc
        dangling = []
        for entry in data.get("connections", []):
            if model._names_a_missing_port(entry):
                dangling.append(entry)
                continue
            try:
                conn = model.connect(entry["src"], entry["dst"])
            except (ModelError, KeyError) as exc:
                raise ModelError(
                    f"could not connect {entry.get('src')} → "
                    f"{entry.get('dst')}: {exc}"
                ) from exc
            conn.extra.update(unknown_wire_keys(entry))
            if "bend" in entry:
                model.bends[str(conn)] = float(entry["bend"])
        for entry in dangling:
            model._reattach(entry)
        model.annotations = [
            {**a, "text": str(a.get("text", "")), "x": float(a.get("x", 0.0)),
             "y": float(a.get("y", 0.0))}
            for a in data.get("annotations", [])]
        model.signal_names = {str(k): str(v) for k, v in
                              (data.get("signal_names") or {}).items()}
        # Files from before model scripts have none; an entry without a path is
        # dropped rather than failing the open.
        scripts = data.get("scripts") or []
        model.scripts = [s for s in (ModelScript.from_entry(e) for e in
                                     (scripts if isinstance(scripts, list)
                                      else [])) if s is not None]
        return model

    def _names_a_missing_port(self, entry: dict) -> bool:
        """Whether a saved wire ends on a port its block no longer has."""
        for key, attr in (("src", "outputs"), ("dst", "inputs")):
            head, _, port = str(entry.get(key, "")).partition(".")
            block = self._blocks.get(head)
            if block is not None and port and port not in getattr(block, attr):
                return True
        return False

    def _reattach(self, entry: dict) -> None:
        """
        A wire an earlier version left on a renamed port: put it back when
        the block has one port it can mean, else leave it out. Either way
        :attr:`load_warnings` says so and the model opens.
        """
        ends = {}
        for key, attr in (("src", "outputs"), ("dst", "inputs")):
            head, _, port = str(entry.get(key, "")).partition(".")
            block = self._blocks.get(head)
            ports = [] if block is None else getattr(block, attr)
            if block is not None and port not in ports and len(ports) == 1:
                port = ports[0]
            ends[key] = f"{head}.{port}"
        wire = f"{entry.get('src')} → {entry.get('dst')}"
        try:
            conn = self.connect(ends["src"], ends["dst"])
        except ModelError:
            self.load_warnings.append(
                f"the wire {wire} was left out: its port no longer exists")
            return
        conn.extra.update(unknown_wire_keys(entry))
        self.load_warnings.append(
            f"the wire {wire} named a port that no longer exists; it is "
            f"now {conn}")

    def save(self, path: str | Path) -> None:
        """Write the model; as in Simulink, it takes the file's name."""
        path = Path(path)
        self.name = path.stem
        # Saved somewhere else: relative script paths follow the files.
        rebase(self.scripts, self.path, path)
        text = json.dumps(self.to_dict(), indent=2)
        data = text.replace("\n", os.linesep).encode("utf-8")
        # Written whole beside the target, then swapped in: a failure part
        # way leaves the old file as it was, never a half-written one.
        part = path.with_name(path.name + ".part")
        try:
            part.write_bytes(data)
            os.replace(part, path)
        finally:
            part.unlink(missing_ok=True)
        self.path = path
        self.file_digest = hashlib.sha256(data).hexdigest()

    @classmethod
    def load(cls, path: str | Path) -> SimModel:
        data = Path(path).read_bytes()
        model = cls.from_dict(_parsed(data, Path(path).name))
        model.name = Path(path).stem
        model.path = Path(path)
        model.file_digest = hashlib.sha256(data).hexdigest()
        return model

    def copy(self) -> SimModel:
        model = SimModel.from_dict(self.to_dict())
        model.path = self.path
        model.file_digest = self.file_digest
        return model


def _parsed(data: bytes, name: str) -> dict:
    """The JSON of a model file, or what is wrong with the file."""
    if not data.strip():
        raise ModelError(f"{name} is empty: there is no model in it.")
    try:
        held = json.loads(data.decode("utf-8-sig"))
    except ValueError:              # not UTF-8, or not JSON
        held = None
    if not isinstance(held, dict):
        raise ModelError(f"{name} is damaged, or is not an Evans model.")
    return held


def _jsonable(params: dict[str, Any]) -> dict[str, Any]:
    """Convert numpy values to plain Python so the model round-trips as JSON."""
    import numpy as np

    out: dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, np.ndarray):
            out[key] = value.tolist()
        elif isinstance(value, (np.floating, np.integer)):
            out[key] = value.item()
        else:
            out[key] = value
    return out
