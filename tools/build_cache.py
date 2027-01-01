"""Cache de contingut del build. Tot es pot regenerar esborrant obj/."""
from collections import Counter
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
CACHE = ROOT / "obj" / ".build-cache"
FORCE = False
_written = set()
counts = Counter()


def begin(force):
    """Amb -f no es llegeixen resultats de builds anteriors, ni de ZX0."""
    global FORCE
    FORCE = force
    _written.clear()
    counts.clear()
    toolchain.cache_clear()
    zx0_version.cache_clear()


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _files(paths):
    return {str(p): _digest(p.read_bytes()) if p.is_file() else None
            for p in map(Path, paths)}


def _publish(path, data):
    # Un build interromput no ha de deixar una entrada parcial valida.
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, path)
    _written.add(path)


class Step:
    """Captura les entrades ABANS d'executar. Publica nomes despres de l'exit."""
    def __init__(self, outputs, sources, recipe=()):
        self.outputs = outputs
        self.key = CACHE / (_digest(os.fsencode(outputs[0])) + ".json")
        self.inputs = _files(sources)
        self.recipe = list(recipe)

    def fresh(self):
        reason = "sense registre"
        if FORCE and self.key not in _written:
            reason = "forcat"
        else:
            try:
                old = json.loads(self.key.read_bytes())
                if old["recipe"] != self.recipe:
                    reason = "ordre o eines"
                elif old["inputs"] != self.inputs:
                    reason = next((os.path.basename(k) for k, v in self.inputs.items()
                                   if old["inputs"].get(k) != v), "dependencies")
                elif old["outputs"] != _files(self.outputs):
                    reason = "sortida absent o modificada"
                else:
                    return True
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
        if "--explain" in sys.argv:
            print("  [build] %s (%s)" % (os.path.relpath(self.outputs[0], ROOT), reason))
        return False

    def done(self):
        outputs = _files(self.outputs)
        if None in outputs.values():
            raise FileNotFoundError(next(k for k, v in outputs.items() if v is None))
        record = dict(inputs=self.inputs, recipe=self.recipe, outputs=outputs)
        _publish(self.key, json.dumps(record).encode())


@lru_cache(None)
def toolchain(sdcc, assembler):
    exe = Path(sdcc)
    files = [exe, assembler, exe.with_name("sdcpp" + exe.suffix),
             exe.with_name("sdldz80" + exe.suffix), exe.with_name("sdld" + exe.suffix),
             exe.parent.parent / "lib" / "z80" / "z80.lib",
             exe.parent.parent / "include" / "string.h"]
    return _digest(json.dumps(_files(files)).encode())


@lru_cache(None)
def zx0_version():
    return _digest(json.dumps(_files(sorted((TOOLS / "zx0pkg").glob("*.py")))).encode())


def compress(data, *, classic, quick):
    """Un bloc per contingut i mode. Comprova tambe la integritat del resultat."""
    from zx0pkg.zx0 import zx0_compress
    key = _digest(b"zx0-v1" + zx0_version().encode() + bytes([classic, quick]) + data)
    path = CACHE / "zx0" / key
    if not FORCE or path in _written:
        try:
            raw = path.read_bytes()
            if raw[:32] == hashlib.sha256(key.encode() + raw[32:]).digest():
                counts["reuse"] += 1
                return raw[32:]
        except OSError:
            pass
    out, _ = zx0_compress(data, classic=classic, quick=quick)
    out = bytes(out)
    _publish(path, hashlib.sha256(key.encode() + out).digest() + out)
    counts["zx0"] += 1
    return out
